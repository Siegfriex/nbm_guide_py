# 기술적 의사결정

## 1. Article Index와 Article Body 분리

목록 수집의 identity·발행 metadata와 본문 parsing의 실패·재시도 주기가 다르기
때문입니다. 두 grain을 분리해 body 실패가 article identity를 훼손하지 않게 했습니다.

## 2. rawTitle과 bracket token 보존

`[Music]`, `[현장]` 같은 token은 편집 맥락이지만 문화 taxonomy truth는 아닙니다.
원형을 보존하고 weak editorial signal로만 사용했습니다.

## 3. mention을 바로 map pin으로 만들지 않음

문장에 등장한 상호·작품·브랜드가 실제 방문 가능한 장소라는 보장은 없습니다.
evidence span, verifier, provider observation, canonical identity를 차례로 통과시켰습니다.

## 4. AMBIGUOUS / NOT_FOUND / ERROR 보존

삭제하면 성공률이 과장되고 같은 query를 반복 호출하게 됩니다. 실패 상태도
재현·재검토 가능한 데이터로 남겼습니다.

## 5. TourAPI object와 CanonicalPlace 분리

provider row는 외부 관찰이고 CanonicalPlace는 프로젝트가 책임지는 내부 객체입니다.
외부 응답이 있어도 두 verifier와 좌표·provenance gate를 통과해야 승격됩니다.

## 6. TourAPI taxonomy와 제품 taxonomy 분리

`ContentTypeId/lcls`는 관광 분류이고 8개 제품 category는 화면 탐색 계약입니다.
명시적 release bridge만 사용하고 근거가 부족한 6곳은 UNKNOWN으로 제외했습니다.

## 7. BGE-M3 revision 고정

같은 model name도 revision에 따라 vector가 달라질 수 있습니다. exact revision,
pooling, normalize, dimension과 input hash를 함께 고정했습니다.

## 8. title/body recipe benchmark

제목은 편집 정보가 강하고 본문은 문화 맥락이 풍부합니다. weak Silver에서
TITLE_ONLY, BODY_ONLY, HYBRID를 비교했고 BODY_ONLY를 선택했습니다.

## 9. NxN 유사도를 제품 추천으로 부르지 않음

cosine은 관계 측정입니다. eligibility, direct provenance, 시간, 거리, 다양성,
설명 이유가 결합되기 전에는 제품 추천이 아닙니다.

## 10. Candidate Retrieval과 Ranking 분리

후보 생성 단계는 누락 방지와 provenance 보존, ranking은 제한된 후보 안의 순서
결정이 목적입니다. 한 단계로 합치면 누락 원인을 추적하기 어렵습니다.

## 11. missing feature와 0점 구분

날짜가 없다는 사실은 시간 적합도가 0이라는 뜻이 아닙니다. 존재하는 feature만
분모에 포함해 결측을 불이익으로 위장하지 않았습니다.

## 12. 추천 이유와 evidence 보존

`NEARBY`에는 distance, `MBN_CONNECTED`에는 direct relation이 있어야 합니다.
LLM 문구 대신 deterministic reason code와 source evidence를 보존했습니다.

## 13. unsupported Event를 Place로 변환하지 않음

Event와 Place는 identity와 temporal contract가 다릅니다. frontend enum이 없다는
이유로 CultureEvent 7건을 Place로 바꾸지 않았습니다.

## 14. StoryBundle이 없을 때 빈 배열 유지

article clustering을 editorial Story truth로 포장하지 않았습니다. canonical producer가
없으므로 `stories=[]`를 schema-valid 상태로 공개합니다.

## 15. immutable releaseId와 SHA-256 manifest

동일 입력·config는 같은 releaseId를 만들고 payload bytes가 달라지면 검증이
실패합니다. 이 덕분에 frontend handoff가 mutable latest가 아니라 고정 bundle을
가리킬 수 있습니다.
