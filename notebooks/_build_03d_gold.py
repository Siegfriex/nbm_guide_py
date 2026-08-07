"""Generates notebooks/03dBuildAutonomousLLMGoldAndBenchmark.ipynb.

This notebook does NOT call the LLM itself (a Jupyter kernel cannot invoke
the Workflow/Agent tool) — it consumes a pre-computed intermediate JSON
(`data/10_interim/mbn/autopilot/generator_verifier_raw.json`) produced by
the orchestrating agent's Workflow call, then does everything downstream:
span validation, local adjudication, Gold table assembly, and re-benchmarking
the v4 detector against the new Gold."""
import nbformat as nbf

nb = nbf.v4.new_notebook()
C = []


def md(t):
    C.append(nbf.v4.new_markdown_cell(t))


def code(t):
    C.append(nbf.v4.new_code_cell(t))


md(r"""# 03d — Build Autonomous LLM Gold (Generator/Verifier/Adjudicator) and Benchmark

**PURPOSE**: Replace the weaker `AI_MULTI_AGENT_SILVER` label authority
(4 independent-read agents, no cross-verification — confirmed
`SILVER_RULE_STOP_CONFIRMED` by the prior audit) with a genuine
multi-pass **Autonomous LLM Gold**: 3 independent generators + 2 independent
verifiers per article, span-validated, then adjudicated by deterministic
agreement rules (`src/validation/autonomous_gold.py`) — never
`HUMAN_GOLD`/`HUMAN_VALIDATED`. Then re-benchmark the current best detector
(`culture_key_rules_v4_context_gate_score_rebalance`) against this new Gold
across both life and culture.

**INPUT**:
- `data/10_interim/mbn/autopilot/combined_gold_manifest.parquet` (30 articles: 20 life + 10 culture, from 02d)
- `data/10_interim/mbn/autopilot/generator_verifier_raw.json` — raw Generator-A/B/C and Verifier-A/B outputs, produced by a Workflow call the orchestrating agent ran OUTSIDE this notebook (a Jupyter kernel has no path to invoke the Workflow/Agent tool itself; this is the one unavoidable hybrid step, and every artifact this notebook produces from it is still fully re-derivable/re-runnable given that one frozen input file).

**OUTPUT**: `data/20_processed/mbn/gold/{llm_gold_mentions,llm_gold_article_summary,llm_gold_conflicts,llm_gold_abstentions,llm_gold_provenance}.parquet`,
`data/80_quality/mbn/gold/llm_gold_quality_report.json`,
`data/80_quality/mbn/autopilot/culture_entity_evaluation.json`.

**DEPENDENCIES**: pandas, pyarrow, `src.validation.autonomous_gold`,
`src.validation.pilot_evaluation`, `src.text.culture_key_rules_v4`.

**PARAMETERS**: `GOLD_CONFIRMED_THRESHOLD=0.85`, `GOLD_PROVISIONAL_THRESHOLD=0.70` (src/validation/autonomous_gold.py).

**ASSUMPTIONS**: a generator/verifier candidate is matched to others within
the same article by exact `(blockIndex, normalizedMention)` — two
generators proposing slightly different surface forms for what a human
would consider the same entity are treated as separate adjudication units
rather than fuzzy-merged; this is a documented simplification, not a claim
of semantic equivalence.

**SIDE EFFECTS**: writes the Gold tables and reports above. Zero network
calls, zero embedding calls (this notebook only reads the already-collected
Workflow output; it makes no LLM calls of its own).

**FAIL CONDITIONS**: raises on primary-key violations in `llm_gold_mentions`
(`goldMentionId` must be unique) or if any mention with `goldStatus in
{LLM_GOLD_CONFIRMED, LLM_GOLD_PROVISIONAL}` fails the literal-substring span
check — a confirmed/provisional Gold row can never contain a hallucinated
span.""")

md("## 1 — Bootstrap, load manifest + raw generator/verifier output")
code(r"""import sys
from pathlib import Path


def _find_repo_root(start: Path) -> Path:
    for candidate in [start, *start.parents]:
        if (candidate / ".git").is_dir():
            return candidate
    raise RuntimeError(f"Could not locate repo root (.git marker) from {start}")


REPO_ROOT = _find_repo_root(Path.cwd())
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
print("REPO_ROOT:", REPO_ROOT)""")

code(r"""import json
from datetime import datetime, timezone

import pandas as pd

from src.io.paths import data_dir, ensure_parent
from src.io.parquet_io import read_table, write_table
from src.io.hashing import sha256_file, sha256_text
from src.validation.checks import assert_primary_key
from src.validation.autonomous_gold import validate_mention, adjudicate_mention, ALLOWED_KEY_TYPES

EXECUTION_TIMESTAMP = datetime.now(timezone.utc).isoformat()
AUTOPILOT_INTERIM_DIR = data_dir(REPO_ROOT, "10_interim", "mbn", "autopilot")
GOLD_PROCESSED_DIR = data_dir(REPO_ROOT, "20_processed", "mbn", "gold")
GOLD_QUALITY_DIR = data_dir(REPO_ROOT, "80_quality", "mbn", "gold")
AUTOPILOT_QUALITY_DIR = data_dir(REPO_ROOT, "80_quality", "mbn", "autopilot")
for d in (GOLD_PROCESSED_DIR, GOLD_QUALITY_DIR, AUTOPILOT_QUALITY_DIR):
    d.mkdir(parents=True, exist_ok=True)

manifest = read_table(AUTOPILOT_INTERIM_DIR / "combined_gold_manifest")
RAW_PATH = AUTOPILOT_INTERIM_DIR / "generator_verifier_raw.json"
RAW_SHA256 = sha256_file(RAW_PATH)
with open(RAW_PATH, encoding="utf-8") as f:
    raw_results = json.load(f)

print("manifest articles:", len(manifest), "| raw results articles:", len(raw_results), "| raw sha256:", RAW_SHA256)

label_by_article = dict(zip(manifest["articleId"], manifest["label"]))
section_by_article = dict(zip(manifest["articleId"], manifest["section"]))

# block text lookup, needed for literal-substring span validation
life_blocks = read_table(data_dir(REPO_ROOT, "20_processed", "mbn", "life", "article_body_block"))
culture_blocks = read_table(data_dir(REPO_ROOT, "20_processed", "mbn", "culture", "article_body_block"))
all_blocks = pd.concat([life_blocks, culture_blocks], ignore_index=True)
block_text_lookup = {(str(r.articleId), int(r.blockIndex)): r.cleanText for r in all_blocks.itertuples()}
print("block_text_lookup entries:", len(block_text_lookup))""")

md("## 2 — Span-validate every generator candidate (spec §15) before it can influence adjudication")
code(r"""validated_candidates_by_article = {}
rejected_candidates = []

for article_result in raw_results:
    article_id = str(article_result["articleId"])
    kept = []
    for cand in article_result.get("candidates", []):
        block_text = block_text_lookup.get((article_id, cand.get("blockIndex")), "")
        v = validate_mention(cand.get("mentionText", ""), cand.get("normalizedMention", ""), cand.get("keyType", ""), block_text)
        cand = {**cand, "articleId": article_id}
        if v.valid:
            kept.append(cand)
        else:
            rejected_candidates.append({**cand, "rejectionReason": v.reason})
    validated_candidates_by_article[article_id] = kept

print("articles with candidates:", len(validated_candidates_by_article))
print("total validated candidates:", sum(len(v) for v in validated_candidates_by_article.values()))
print("total LLM_REJECT (hallucinated/invalid span) candidates:", len(rejected_candidates))
if rejected_candidates:
    print("sample rejects:", rejected_candidates[:3])""")

md("## 3 — Group validated candidates into adjudication units and adjudicate (spec §17-19)")
code(r"""def verifier_verdicts_for(article_result, block_index, normalized_mention, original_candidates):
    verdicts = []
    for ver in article_result.get("verifiers", []):
        ver_result = ver.get("result", {})
        for vv in ver_result.get("verdicts", []):
            idx = vv.get("candidateIndex")
            if idx is None or idx >= len(original_candidates):
                continue
            oc = original_candidates[idx]
            if oc.get("blockIndex") == block_index and oc.get("normalizedMention", "").strip() == normalized_mention.strip():
                verdicts.append({"verdict": vv.get("verdict", "ABSTAIN"), "variant": ver.get("variant")})
    return verdicts


gold_rows = []
conflict_rows = []
abstention_rows = []
mention_seq = 0

for article_result in raw_results:
    article_id = str(article_result["articleId"])
    original_candidates = article_result.get("candidates", [])
    validated = validated_candidates_by_article.get(article_id, [])

    groups = {}
    for c in validated:
        key = (c["blockIndex"], c["normalizedMention"].strip())
        groups.setdefault(key, []).append(c)

    for (block_index, normalized_mention), group_candidates in groups.items():
        evidence_text = block_text_lookup.get((article_id, block_index), "")
        verdicts = verifier_verdicts_for(article_result, block_index, normalized_mention, original_candidates)
        result = adjudicate_mention(group_candidates, verdicts, evidence_text)

        mention_seq += 1
        gold_mention_id = f"gold_{mention_seq:05d}"
        row = {
            "goldMentionId": gold_mention_id,
            "articleId": article_id,
            "blockIndex": block_index,
            "mentionText": group_candidates[0]["mentionText"],
            "normalizedMention": result.normalizedMention,
            "keyType": result.keyType,
            "shouldResolve": bool(any(c.get("shouldResolve") for c in group_candidates)),
            "shouldMap": bool(any(c.get("shouldMap") for c in group_candidates)),
            "goldStatus": result.goldStatus,
            "goldConfidence": result.goldConfidence,
            "generatorAgreement": result.generatorAgreement,
            "verifierAgreement": result.verifierAgreement,
            "evidenceText": evidence_text,
            "modelIds": sorted({c.get("generatorVariant") for c in group_candidates}),
            "promptVersions": ["generator@1", "verifier@1"],
            "adjudicatorVersion": "autonomous_gold@1",
            "generatedAt": EXECUTION_TIMESTAMP,
            "labelAuthority": "AUTONOMOUS_LLM_GOLD",
        }
        gold_rows.append(row)
        if result.goldStatus == "LLM_CONFLICT":
            conflict_rows.append(row)
        elif result.goldStatus == "LLM_ABSTAIN":
            abstention_rows.append(row)

llm_gold_mentions = pd.DataFrame(gold_rows)
assert_primary_key(llm_gold_mentions, ["goldMentionId"], context="llm_gold_mentions")
print("llm_gold_mentions rows:", len(llm_gold_mentions))
print(llm_gold_mentions["goldStatus"].value_counts())""")

md("## 4 — Hard safety check: no confirmed/provisional Gold row may contain a hallucinated span")
code(r"""confirmed_or_provisional = llm_gold_mentions[llm_gold_mentions["goldStatus"].isin(["LLM_GOLD_CONFIRMED", "LLM_GOLD_PROVISIONAL"])]
span_failures = []
for r in confirmed_or_provisional.itertuples():
    block_text = block_text_lookup.get((r.articleId, r.blockIndex), "")
    if r.mentionText not in block_text:
        span_failures.append(r.goldMentionId)

print("confirmed/provisional rows:", len(confirmed_or_provisional), "| span failures:", len(span_failures))
assert len(span_failures) == 0, f"hallucinated span in confirmed/provisional Gold: {span_failures}"
print("LLM hallucinated span count in confirmed Gold = 0 -- PASSED")""")

md("## 5 — Article-level summary, provenance, and quality report")
code(r"""article_rows = []
for aid in manifest["articleId"]:
    sub = llm_gold_mentions[llm_gold_mentions["articleId"] == aid]
    article_rows.append({
        "articleId": aid,
        "section": section_by_article.get(aid),
        "label": label_by_article.get(aid),
        "mentionCount": len(sub),
        "confirmedCount": int((sub["goldStatus"] == "LLM_GOLD_CONFIRMED").sum()),
        "provisionalCount": int((sub["goldStatus"] == "LLM_GOLD_PROVISIONAL").sum()),
        "conflictCount": int((sub["goldStatus"] == "LLM_CONFLICT").sum()),
        "abstainCount": int((sub["goldStatus"] == "LLM_ABSTAIN").sum()),
    })
llm_gold_article_summary = pd.DataFrame(article_rows)
llm_gold_conflicts = pd.DataFrame(conflict_rows)
llm_gold_abstentions = pd.DataFrame(abstention_rows)

llm_gold_provenance = pd.DataFrame([{
    "runId": "autonomous_gold_" + EXECUTION_TIMESTAMP.replace(":", "").replace("-", "").replace(".", ""),
    "generatorPromptVersion": "generator@1",
    "verifierPromptVersion": "verifier@1",
    "adjudicatorVersion": "autonomous_gold@1",
    "rawInputPath": str(RAW_PATH.relative_to(REPO_ROOT)),
    "rawInputSha256": RAW_SHA256,
    "generatedAt": EXECUTION_TIMESTAMP,
    "labelAuthority": "AUTONOMOUS_LLM_GOLD",
}])

mentions_manifest = write_table(llm_gold_mentions, GOLD_PROCESSED_DIR / "llm_gold_mentions", required_columns=["goldMentionId", "articleId"])
summary_manifest = write_table(llm_gold_article_summary, GOLD_PROCESSED_DIR / "llm_gold_article_summary")
conflicts_manifest = write_table(llm_gold_conflicts, GOLD_PROCESSED_DIR / "llm_gold_conflicts")
abstentions_manifest = write_table(llm_gold_abstentions, GOLD_PROCESSED_DIR / "llm_gold_abstentions")
provenance_manifest = write_table(llm_gold_provenance, GOLD_PROCESSED_DIR / "llm_gold_provenance")

evidence_coverage = float((llm_gold_mentions["evidenceText"].astype(str).str.len() > 0).mean()) if len(llm_gold_mentions) else None
literal_span_validity = 1.0 - (len(span_failures) / max(len(confirmed_or_provisional), 1))
conflict_rate = len(conflict_rows) / max(len(llm_gold_mentions), 1)

quality_report = {
    "runId": llm_gold_provenance.iloc[0]["runId"],
    "generatedAt": EXECUTION_TIMESTAMP,
    "totalMentions": len(llm_gold_mentions),
    "statusCounts": llm_gold_mentions["goldStatus"].value_counts().to_dict(),
    "rejectedByspanValidation": len(rejected_candidates),
    "confirmedGoldEvidenceCoverage": evidence_coverage,
    "confirmedGoldLiteralSpanValidity": literal_span_validity,
    "llmHardConflictRate": conflict_rate,
    "hallucinatedMentionCount": len(span_failures),
}
with open(GOLD_QUALITY_DIR / "llm_gold_quality_report.json", "w", encoding="utf-8") as f:
    json.dump(quality_report, f, ensure_ascii=False, indent=2, default=str)

print(json.dumps(quality_report, ensure_ascii=False, indent=2, default=str))""")

md("## 6 — Benchmark the current-best detector (v4) against the new Autonomous LLM Gold")
code(r"""from src.text.culture_key_rules_v4 import extract_candidates_for_article as v4_extract
from src.validation.pilot_evaluation import evaluate as pilot_evaluate

blocks_by_article = {aid: grp.sort_values("blockIndex").to_dict("records") for aid, grp in all_blocks[all_blocks["articleId"].isin(manifest["articleId"])].groupby("articleId")}

detector_rows = []
for aid, blocks in blocks_by_article.items():
    detector_rows.extend(v4_extract(blocks, label_by_article.get(aid), REPO_ROOT))
detector_candidates = pd.DataFrame(detector_rows)
if len(detector_candidates):
    detector_candidates.insert(0, "cultureKeyId", [f"{r.articleId}_bench_{i+1:04d}" for i, r in enumerate(detector_candidates.itertuples())])

# adapt llm_gold_mentions (CONFIRMED+PROVISIONAL only) to the pilot_evaluation.py gold schema
gold_for_eval = confirmed_or_provisional.rename(columns={"mentionText": "expectedMention", "keyType": "expectedKeyType"}).copy()
gold_for_eval["expectedShouldMap"] = gold_for_eval["shouldMap"]
gold_for_eval["notes"] = ""

manifest_for_eval = manifest.rename(columns={"pilotRole": "pilotRole"})  # already compatible

metrics = pilot_evaluate(detector_candidates, gold_for_eval, manifest_for_eval)
culture_entity_evaluation = {
    "benchmarkedDetectorVersion": "culture_key_rules_v4_context_gate_score_rebalance@1",
    "goldSource": "AUTONOMOUS_LLM_GOLD",
    "combinedArticleCount": len(manifest),
    **{k: v for k, v in metrics.items() if k != "counts"},
    "countsDetail": metrics["counts"],
}
with open(AUTOPILOT_QUALITY_DIR / "culture_entity_evaluation.json", "w", encoding="utf-8") as f:
    json.dump(culture_entity_evaluation, f, ensure_ascii=False, indent=2, default=str)

print(json.dumps({k: v for k, v in culture_entity_evaluation.items() if k != "countsDetail"}, ensure_ascii=False, indent=2, default=str))""")

md("## Closing summary")
code(r"""print("=== ROW COUNTS ===")
print({
    "llm_gold_mentions": len(llm_gold_mentions), "llm_gold_article_summary": len(llm_gold_article_summary),
    "llm_gold_conflicts": len(llm_gold_conflicts), "llm_gold_abstentions": len(llm_gold_abstentions),
})
print("=== STATUS COUNTS ===")
print(quality_report["statusCounts"])
print("=== BENCHMARK ===")
print({k: v for k, v in culture_entity_evaluation.items() if k not in ("countsDetail",)})
print("=== OUTPUT PATHS ===")
for m in (mentions_manifest, summary_manifest, conflicts_manifest, abstentions_manifest, provenance_manifest):
    print(" ", m["parquet_path"])
print("=== NEXT ===")
print("  03eBuildPreProviderAndEmbeddingInputs.ipynb")""")

nb["cells"] = C
with open("notebooks/03dBuildAutonomousLLMGoldAndBenchmark.ipynb", "w", encoding="utf-8") as f:
    nbf.write(nb, f)
print("wrote notebooks/03dBuildAutonomousLLMGoldAndBenchmark.ipynb with", len(C), "cells")
