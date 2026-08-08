# 공개 데이터 고지

이 저장소는 MBN GUIDE의 공개 검증용 파생 데이터만 제공합니다. 원천 데이터를
재배포하는 저장소가 아닙니다.

## MBN 기사

- 기사 원문 본문과 raw HTML은 포함하지 않습니다.
- 공개 release에 필요한 기사 ID, 제목, 발행 시각, 원문 URL, 편집 label,
  연결된 장소 ID와 provenance만 제공합니다.
- 기사 저작권은 원저작권자에게 있습니다. 공개 URL은 출처 확인을 위한
  provenance입니다.

## 한국관광공사 TourAPI

- 제공기관은 한국관광공사입니다.
- 공개 snapshot은 `ContentTypeId`, 분류 코드, 좌표를 근거로 검증된 내부
  `CanonicalPlace` projection만 포함합니다.
- provider 원본 응답, 요청 URL, 서비스키는 공개하지 않습니다.
- 이미지 URL은 현재 공개 release에서 사용하지 않습니다. 향후 사용 시
  `cpyrhtDivCd`를 함께 보존하고 저작권 유형을 확인해야 합니다.

## Embedding

- 모델 ID, 고정 revision, 차원, row 수, 수치 QA와 소수 score sample만
  공개합니다.
- 전체 embedding vector, model weight, cache는 포함하지 않습니다.

## Provider와 LLM

- provider raw response와 내부 LLM prompt/response는 공개하지 않습니다.
- 공개 데이터에는 검증된 canonical projection, aggregate gate와 해시만
  포함합니다.

## Frontend 화면

- `docs/images/vercel/` 이미지는 명시된 Vercel URL을 Playwright 계열
  브라우저 자동화로 직접 열어 생성한 실행 증거입니다.
- 화면 캡처는 특정 시점의 배포 상태를 보여주며, 상시 가용성이나 외부
  상거래 기능을 보증하지 않습니다.
