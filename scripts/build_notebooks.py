#!/usr/bin/env python3
"""공개 검증 Notebook의 설명·입력·마지막 gate 형식을 고정한다."""

from __future__ import annotations

from pathlib import Path

import nbformat as nbf


ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK_DIR = ROOT / "notebooks"


def header(purpose: str, inputs: str, outputs: str, assumptions: str, failures: str) -> str:
    return f"""# {purpose}

## PURPOSE
{purpose}

## INPUT
{inputs}

## OUTPUT
{outputs}

## DEPENDENCIES
`pandas`, `pyarrow`, `numpy`와 이 저장소의 `src/portfolio`만 사용합니다.

## PARAMETERS
`RELEASE_ID = \"mbn-guide-701011c9608e4524\"`, 허용 오차는 Notebook 안에 고정합니다.

## ASSUMPTIONS
{assumptions}

## SIDE EFFECTS
원천·release를 수정하지 않습니다. 화면 표시와 read-only 검증만 수행합니다.

## FAIL CONDITIONS
{failures}
"""


SETUP = """from pathlib import Path
import hashlib, json, sys
import numpy as np
import pandas as pd

ROOT = Path.cwd().resolve()
if not (ROOT / 'data/public_release').exists():
    ROOT = ROOT.parent
sys.path.insert(0, str(ROOT / 'src'))
RELEASE_ID = 'mbn-guide-701011c9608e4524'
"""


def notebook(cells: list, path: str) -> None:
    nb = nbf.v4.new_notebook(
        cells=cells,
        metadata={
            "kernelspec": {
                "display_name": "MBN GUIDE Public Evidence",
                "language": "python",
                "name": "nbm-guide-public",
            },
            "language_info": {"name": "python", "version": "3.12"},
        },
    )
    nbf.write(nb, NOTEBOOK_DIR / path)


def main() -> int:
    NOTEBOOK_DIR.mkdir(parents=True, exist_ok=True)
    notebook(
        [
            nbf.v4.new_markdown_cell(header(
                "00 공개 스냅샷 검증",
                "immutable release JSON, Claim Registry, M14R1 gate",
                "manifest bytes/SHA/rows, PK/FK, 좌표, claim 수",
                "공개 snapshot은 원문 body와 전체 vector를 포함하지 않습니다.",
                "manifest mismatch, duplicate, broken FK, invalid coordinate, missing whyItMatters가 하나라도 발생하면 실패합니다.",
            )),
            nbf.v4.new_code_cell(SETUP),
            nbf.v4.new_code_cell("""from portfolio.io import load_json, release_root
from portfolio.validation import validate_release, sha256_file

release_dir = release_root(RELEASE_ID, ROOT)
report = validate_release(release_dir)
claims = load_json(ROOT / 'data/evidence/portfolio_claims.json')
gate = load_json(ROOT / 'data/evidence/upstream_gates/m14r1_final_gate.json')
assert report['pass'], report
assert gate['promotionVerdict'] == 'FRONTEND_READY'
assert len(claims['claims']) == 20
pd.DataFrame(report['fileChecks'])"""),
            nbf.v4.new_code_cell("""output_path = release_dir / 'manifest.json'
print('ROW COUNTS', report['recordCounts'])
print('NULL COUNTS', {'manifestFileFailures': len(report['manifestFileFailures'])})
print('DUPLICATES', report['duplicateIds'])
print('QUALITY METRICS', {'brokenFK': report['brokenFK'], 'invalidCoordinates': report['invalidCoordinates'], 'missingWhyItMatters': report['missingWhyItMatters'], 'promotionVerdict': gate['promotionVerdict']})
print('OUTPUT PATH', output_path.relative_to(ROOT))
print('OUTPUT HASH', sha256_file(output_path))
print('NEXT NOTEBOOK', '01장소검증과지오코딩증거.ipynb')"""),
        ],
        "00공개스냅샷검증.ipynb",
    )
    notebook(
        [
            nbf.v4.new_markdown_cell(header(
                "01 장소 검증과 지오코딩 증거",
                "geo resolution 공개 sample, 공개 Place projection, M7 aggregate gate",
                "resolution 상태 분포, map eligibility, 좌표·provenance 검증",
                "provider observation은 내부 CanonicalPlace와 다른 grain입니다.",
                "AUTO_RESOLVED 외 상태의 map pin, 좌표 범위 오류, provenance 누락이 발생하면 실패합니다.",
            )),
            nbf.v4.new_code_cell(SETUP),
            nbf.v4.new_code_cell("""from portfolio.io import load_json, release_root
from portfolio.validation import sha256_file

sample_path = ROOT / 'data/public_samples/geo_resolution_sample.parquet'
geo = pd.read_parquet(sample_path)
release_dir = release_root(RELEASE_ID, ROOT)
places = load_json(release_dir / 'places.json')['places']
quality = load_json(ROOT / 'data/evidence/upstream_gates/geo_quality_report.json')
status = geo['resolutionStatus'].value_counts().sort_index()
assert quality['invalidCoordinateCount'] == 0
assert quality['brokenProvenanceCount'] == 0
assert all(p['provenance']['sourceArticleIds'] for p in places)
status.to_frame('sampleRows')"""),
            nbf.v4.new_code_cell("""print('ROW COUNTS', {'sample': len(geo), 'projectedPlaces': len(places)})
print('NULL COUNTS', geo.isna().sum().to_dict())
print('DUPLICATES', int(geo['queryId'].duplicated().sum()))
print('QUALITY METRICS', {'resolved': quality['resolutionCounts']['AUTO_RESOLVED'], 'ambiguous': quality['resolutionCounts']['AMBIGUOUS'], 'notFound': quality['resolutionCounts']['NOT_FOUND'], 'invalidCoordinate': quality['invalidCoordinateCount'], 'brokenProvenance': quality['brokenProvenanceCount']})
print('OUTPUT PATH', sample_path.relative_to(ROOT))
print('OUTPUT HASH', sha256_file(sample_path))
print('NEXT NOTEBOOK', '02임베딩과의미관계검증.ipynb')"""),
        ],
        "01장소검증과지오코딩증거.ipynb",
    )
    notebook(
        [
            nbf.v4.new_markdown_cell(header(
                "02 임베딩과 의미 관계 검증",
                "M8 aggregate gate와 M9 semantic relation 공개 sample",
                "BGE-M3 contract, BODY_ONLY 수식 mismatch, rank 분포",
                "전체 vector 없이 공개 score component로 수식을 재현합니다.",
                "model/revision mismatch, NaN/Inf, BODY_ONLY 수식 mismatch가 발생하면 실패합니다.",
            )),
            nbf.v4.new_code_cell(SETUP),
            nbf.v4.new_code_cell("""from portfolio.io import load_json
from portfolio.similarity import formula_mismatch_count
from portfolio.validation import sha256_file

sample_path = ROOT / 'data/public_samples/semantic_relation_sample.parquet'
relations = pd.read_parquet(sample_path)
m8 = load_json(ROOT / 'data/evidence/upstream_gates/m8_final_gate.json')
m9 = load_json(ROOT / 'data/evidence/upstream_gates/semantic_relation_quality_report.json')
mismatch = formula_mismatch_count(relations)
assert m8['selectedModel']['modelId'] == 'BAAI/bge-m3'
assert m8['selectedModel']['revision'] == '5617a9f61b028005a4858fdac845db406aefb181'
assert mismatch == 0
relations.groupby('retrievalRank')['semanticSimilarity'].agg(['count', 'mean', 'min', 'max'])"""),
            nbf.v4.new_code_cell("""print('ROW COUNTS', {'sampleRelations': len(relations), **m9['counts']})
print('NULL COUNTS', relations.isna().sum().to_dict())
print('DUPLICATES', int(relations['relationId'].duplicated().sum()))
print('QUALITY METRICS', {'formulaMismatch': mismatch, 'modelId': m8['selectedModel']['modelId'], 'dimension': m8['vectorChecks']['article_title_embeddings.npy']['dimension'], 'selectedRecipe': m9['recipe']['selectedRecipe']})
print('OUTPUT PATH', sample_path.relative_to(ROOT))
print('OUTPUT HASH', sha256_file(sample_path))
print('NEXT NOTEBOOK', '03추천순위화재현.ipynb')"""),
        ],
        "02임베딩과의미관계검증.ipynb",
    )
    notebook(
        [
            nbf.v4.new_markdown_cell(header(
                "03 추천 순위화 재현",
                "M12 ranking feature 공개 sample과 공개 ranking config",
                "feature contribution 합, missing feature mask, candidate set 분포",
                "missing feature는 0점이 아니라 active weight 분모에서 제외됩니다.",
                "contribution 합과 baseScore mismatch, non-finite score가 발생하면 실패합니다.",
            )),
            nbf.v4.new_code_cell(SETUP),
            nbf.v4.new_code_cell("""from portfolio.validation import sha256_file

sample_path = ROOT / 'data/public_samples/ranking_feature_sample.parquet'
ranking = pd.read_parquet(sample_path)
contribution_columns = ['semanticContribution', 'contextContribution', 'editorialWeakContribution', 'recencyContribution', 'directContribution', 'temporalContribution', 'geoContribution', 'entitySemanticContribution']
recomputed = ranking[contribution_columns].fillna(0).sum(axis=1)
mismatch = int((np.abs(recomputed - ranking['baseScore']) > 1e-8).sum())
nonfinite = int((~np.isfinite(ranking['baseScore']) | ~np.isfinite(ranking['finalScore'])).sum())
assert mismatch == 0
assert nonfinite == 0
ranking.groupby('candidateSet').agg(rows=('candidateId', 'size'), meanBaseScore=('baseScore', 'mean'), selected=('selectedForProjection', 'sum'))"""),
            nbf.v4.new_code_cell("""print('ROW COUNTS', {'sample': len(ranking), 'candidateSets': ranking['candidateSet'].nunique()})
print('NULL COUNTS', ranking.isna().sum().to_dict())
print('DUPLICATES', int(ranking['candidateId'].duplicated().sum()))
print('QUALITY METRICS', {'baseFormulaMismatch': mismatch, 'nonFinite': nonfinite, 'missingFeatureRows': int(ranking['availableFeatureMask'].notna().sum())})
print('OUTPUT PATH', sample_path.relative_to(ROOT))
print('OUTPUT HASH', sha256_file(sample_path))
print('NEXT NOTEBOOK', '04릴리스무결성검증.ipynb')"""),
        ],
        "03추천순위화재현.ipynb",
    )
    notebook(
        [
            nbf.v4.new_markdown_cell(header(
                "04 릴리스 무결성 검증",
                "M14R1 immutable frontend bundle과 final gate",
                "file별 bytes/SHA/rows, release projection conservation, security gate",
                "manifest 자체는 재귀 self-hash를 갖지 않으며 payload만 검증합니다.",
                "hash/byte/row mismatch, missing reason, secret leak, unsupported coercion이 발생하면 실패합니다.",
            )),
            nbf.v4.new_code_cell(SETUP),
            nbf.v4.new_code_cell("""from portfolio.io import load_json, release_root
from portfolio.validation import validate_release, sha256_file

release_dir = release_root(RELEASE_ID, ROOT)
report = validate_release(release_dir)
gate = load_json(ROOT / 'data/evidence/upstream_gates/m14r1_final_gate.json')
quality = load_json(release_dir / 'quality_report.json')
critical = ['jsonParseErrors', 'duplicateIds', 'duplicateRecommendations', 'duplicateRelatedArticles', 'brokenFK', 'manifestMismatch', 'hashMismatch', 'byteMismatch', 'secretLeak']
assert report['pass']
assert all(gate[key] == 0 for key in critical)
assert quality['projectedRecommendations'] + quality['relatedArticles']['projected'] + quality['excludedRecommendations'] == quality['m12Recommendations']
pd.DataFrame(report['fileChecks'])"""),
            nbf.v4.new_code_cell("""manifest_path = release_dir / 'manifest.json'
print('ROW COUNTS', report['recordCounts'])
print('NULL COUNTS', {'manifestFileFailures': len(report['manifestFileFailures'])})
print('DUPLICATES', report['duplicateIds'])
print('QUALITY METRICS', {'brokenFK': report['brokenFK'], 'invalidCoordinates': report['invalidCoordinates'], 'hashMismatch': gate['hashMismatch'], 'secretLeak': gate['secretLeak'], 'promotionVerdict': gate['promotionVerdict']})
print('OUTPUT PATH', manifest_path.relative_to(ROOT))
print('OUTPUT HASH', sha256_file(manifest_path))
print('NEXT NOTEBOOK', '없음 — nbm_guides 포트폴리오 인덱스로 이동')"""),
        ],
        "04릴리스무결성검증.ipynb",
    )
    print("notebooks=5")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
