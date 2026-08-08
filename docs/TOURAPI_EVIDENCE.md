# TourAPI 근거와 공개 정책

## 기술 경계

- service: 한국관광공사 국문관광정보서비스 `KorService2`
- identity: provider `contentid`는 내부 `canonicalPlaceId`와 다릅니다.
- 분류: `ContentTypeId`와 `lclsSystm1/2/3`를 별도 보존합니다.
- 좌표: `mapX/mapY`를 WGS84 경도/위도로 검증합니다.
- 지역: 법정동 code와 거리 기반 조회는 query evidence이며 identity 자체가 아닙니다.
- 이미지: URL을 사용할 때 `cpyrhtDivCd`를 함께 보존해야 합니다.

기술 명세는 한국관광공사 TourAPI 활용매뉴얼 v4.4를 우선 authority로, 활용 신청
절차는 TourAPI 4.0 활용 신청 매뉴얼 v3.3을 별도 운영 참고로 취급합니다. 공개
공공데이터포털의 서비스 변경 공지도 `cpyrhtDivCd`가 이미지 공공누리 유형
응답변수임을 명시합니다.

- 공공데이터포털 공지: <https://www.data.go.kr/bbs/ntc/selectNotice.do?originId=NOTICE_0000000002991>

## 공개하지 않는 것

서비스키, raw request URL, provider response body, credential cache는 이 저장소에
없습니다. Notebook은 실제 TourAPI를 호출하지 않으며 공개 sample과 gate만 읽습니다.
