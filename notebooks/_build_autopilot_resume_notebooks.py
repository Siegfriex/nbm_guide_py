"""Generate the notebook-first control-plane notebooks for the resumed run.

This file is only a notebook template builder. Pipeline execution remains
visible in, and is invoked from, the generated notebooks.
"""
from pathlib import Path

import nbformat as nbf


ROOT = Path(__file__).resolve().parent


def write_notebook(name: str, title: str, description: str, call: str) -> None:
    nb = nbf.v4.new_notebook()
    nb["metadata"] = {"kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"}, "language_info": {"name": "python", "version": "3"}}
    nb["cells"] = [
        nbf.v4.new_markdown_cell(f"# {title}\n\n{description}\n\n- LOCAL ONLY: provider, geocoding, embedding, vector search are not invoked.\n- Run-scoped outputs: `run_20260808_pre_api`.\n- Authority label: `AUTONOMOUS_LLM_GOLD`, never Human Gold."),
        nbf.v4.new_code_cell("import os, sys\nfrom pathlib import Path\nREPO_ROOT = Path.cwd().resolve().parent if Path.cwd().name == 'notebooks' else Path.cwd().resolve()\nos.chdir(REPO_ROOT)\nif str(REPO_ROOT) not in sys.path: sys.path.insert(0, str(REPO_ROOT))\nfrom src.validation.autopilot_resume import *\nassert (REPO_ROOT / '.git').exists(), REPO_ROOT"),
        nbf.v4.new_markdown_cell("## Execute\n\nThis cell writes only validated, run-scoped local artifacts. It will fail closed if the recovered JSON hashes, article coverage, source roles, literal spans, or agreed schemas are invalid."),
        nbf.v4.new_code_cell(call),
        nbf.v4.new_markdown_cell("## Output\n\nInspect the printed result and the stage manifest. Do not treat an Autonomous LLM Gold metric as human-validated or production accuracy."),
    ]
    nbf.write(nb, ROOT / name)


write_notebook(
    "03dAdjudicateAutonomousLLMGold.ipynb",
    "03d — Autonomous LLM Gold 결정론적 adjudication",
    "Generator A/B/C와 Verifier A/B의 고정 JSON을 role-scoped adapter로 읽어 원문 literal span, distinct-role agreement, correction conflict를 검증한 뒤 conflict-only adjudication을 반영한다.",
    "result = adjudicate(REPO_ROOT)\nprint(result['quality'])\nprint(result['goldRoot'])",
)
write_notebook(
    "03eBenchmarkCultureEntityExtractor.ipynb",
    "03e — Culture Entity Extractor Benchmark",
    "동결된 combined 30 benchmark에서 rule v4를 Autonomous LLM Gold와 비교한다. LLM-first는 reference leakage를 막기 위해 leave-one-generator-out 진단으로만 표시한다.",
    "result = benchmark(REPO_ROOT)\nprint(result['report']['selectedArchitecture'])\nprint(result['runRoot'] / 'architecture_benchmark_report.json')",
)
write_notebook(
    "03fExtractFullCorpusCultureEntities.ipynb",
    "03f — Full Eligible Corpus Candidate Extraction",
    "life + culture의 실제 parsed/labeled eligible corpus에 rule v4 candidate extractor를 적용한다. 이 결과는 provider 승인 전의 unverified candidate이며 LLM promotion을 가장하지 않는다.",
    "result = full_corpus_pipeline(REPO_ROOT)\nprint(result['quality'])\nprint(result['runRoot'])",
)
write_notebook(
    "03gBuildPreProviderEntityCandidates.ipynb",
    "03g — Local Entity Canonicalization and Pre-provider Candidates",
    "외부 API 없이 type + 정규화된 surface form으로만 보수적으로 그룹화한다. 동일 상호의 다른 지점을 주소 없이 병합하지 않는다.",
    "result = full_corpus_pipeline(REPO_ROOT)\nprint({'entities': len(result['entities']), 'events': len(result['events']), 'queue': len(result['queue'])})",
)
write_notebook(
    "03hBuildArticleCultureEntityGraph.ipynb",
    "03h — Article to Culture Entity Graph",
    "Direct literal evidence만으로 article-to-entity relation과 pre-semantic same-candidate relation을 작성한다. semantic similarity나 recommendation은 계산하지 않는다.",
    "result = full_corpus_pipeline(REPO_ROOT)\nprint({'relations': len(result['relations']), 'preSemantic': len(result['preSemantic'])})",
)
write_notebook(
    "04aBuildEvidenceWhyItMatters.ipynb",
    "04a — Evidence-based Why It Matters",
    "기사의 다음 paragraph 또는 본문 일부만 쓰는 extractive draft를 생성한다. 기사 밖 사실을 생성하지 않는다.",
    "result = full_corpus_pipeline(REPO_ROOT)\nprint({'drafts': len(result['why']), 'methods': result['why']['generationMethod'].value_counts().to_dict() if len(result['why']) else {}})",
)
write_notebook(
    "04bBuildProviderQueryQueue.ipynb",
    "04b — Provider Query Dry-run Queue",
    "실제 Provider API는 호출하지 않고 request draft와 HOLD queue만 생성한다. 모든 row는 executed=false이며 주소·좌표·provider ID를 만들지 않는다.",
    "result = full_corpus_pipeline(REPO_ROOT)\nprint(result['queue']['providerStatus'].value_counts().to_dict() if len(result['queue']) else {})",
)
write_notebook(
    "04cPrepareEmbeddingInputs.ipynb",
    "04c — Pre-embedding Text Inputs",
    "title과 heading-adjacent body chunk의 text/hash/eligibility만 준비한다. embedding vector, cosine similarity, FAISS는 생성하지 않는다.",
    "result = full_corpus_pipeline(REPO_ROOT)\nprint({'titles': len(result['titles']), 'chunks': len(result['chunks'])})",
)
write_notebook(
    "04dValidatePreApiPreEmbedding.ipynb",
    "04d — PRE-API / PRE-EMBEDDING Final Gate",
    "각 상위 stage의 checkpoint를 재검증하고 두 readiness gate를 분리 판정한다. 이 notebook이 run-scoped manifest와 completion report를 작성한다.",
    "result = final_reports(REPO_ROOT)\nprint(result['counts'])\nprint(result['provider']['verdict'], result['embedding']['verdict'])\nprint(result['runRoot'])",
)

print("Generated 9 notebook control-plane files.")
