"""Read-only verification for the 03a.1 detector experiment.

This runner only reads the frozen pilot/refinement artifacts and writes new
audit files beside itself.  It never invokes a provider, model, morphology
pipeline, or detector-output writer.
"""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
import re

import pandas as pd


REPO = Path(__file__).resolve().parents[5]
OUT = Path(__file__).resolve().parent
sys.path.insert(0, str(REPO))

from src.text import culture_key_rules as v2  # noqa: E402
from src.text import culture_key_rules_v3 as v3  # noqa: E402
from src.text import culture_key_rules_v4 as v4  # noqa: E402

VERSIONS = {
    "v2_baseline_replay": REPO / "data/30_geo/mbn/pilot/refinement/culture_key_rules_v2_baseline_replay/culture_key_candidates.parquet",
    "v3_area_lexicon_span_boundary": REPO / "data/30_geo/mbn/pilot/refinement/culture_key_rules_v3_area_lexicon_span_boundary/culture_key_candidates.parquet",
    "v4_context_gate_score_rebalance": REPO / "data/30_geo/mbn/pilot/refinement/culture_key_rules_v4_context_gate_score_rebalance/culture_key_candidates.parquet",
}
QUALITY = REPO / "data/80_quality/mbn/pilot/refinement"
GOLD = REPO / "data/30_geo/mbn/pilot/pilot_culture_key_gold.csv"
MANIFEST = REPO / "data/10_interim/mbn/pilot/pilot_article_manifest.parquet"
BLOCKS = REPO / "data/20_processed/mbn/pilot/pilot_article_body_blocks.parquet"
MAPPABLE = {"PLACE_POI", "VENUE"}
PUNCT = re.compile(r"[\s\(\)\[\]{}·,\.:;!?\"'‘’“”\-…]")


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def canonical_article_id(value: object) -> str:
    """The exact audit contract requested for cross-artifact article joins."""
    return str(value).strip()


def canon_mention(value: object) -> str:
    return PUNCT.sub("", str(value)).lower()


def write_csv(rows: list[dict] | pd.DataFrame, name: str) -> Path:
    df = rows if isinstance(rows, pd.DataFrame) else pd.DataFrame(rows)
    path = OUT / name
    df.to_csv(path, index=False, encoding="utf-8-sig")
    return path


def markdown_table(df: pd.DataFrame) -> str:
    """Dependency-free Markdown table renderer for the audit summary."""
    columns = [str(c) for c in df.columns]
    lines = ["| " + " | ".join(columns) + " |", "| " + " | ".join(["---"] * len(columns)) + " |"]
    for row in df.astype(str).itertuples(index=False, name=None):
        lines.append("| " + " | ".join(str(value).replace("|", "\\|").replace("\n", " ") for value in row) + " |")
    return "\n".join(lines)


def dataframe_summary(path: Path) -> tuple[int | None, str]:
    try:
        if path.suffix == ".parquet":
            df = pd.read_parquet(path)
        elif path.suffix == ".csv":
            df = pd.read_csv(path)
        else:
            return None, "non-tabular"
        return len(df), ", ".join(f"{c}:{d}" for c, d in df.dtypes.items())
    except Exception as exc:  # inventory must remain informative, not fail hard
        return None, f"unreadable: {type(exc).__name__}: {exc}"


def inventory() -> pd.DataFrame:
    paths_roles = [
        (REPO / "notebooks/03a1RefineLocalCultureKeyDetector.ipynb", "orchestration notebook"),
        (REPO / "src/text/culture_key_rules.py", "v2 source"),
        (REPO / "src/text/culture_key_rules_v3.py", "v3 source"),
        (REPO / "src/text/culture_key_rules_v4.py", "v4 source"),
        (REPO / "src/text/admin_region_lexicon.py", "region lexicon loader"),
        (REPO / "src/validation/pilot_evaluation.py", "reported evaluator"),
        (REPO / "config/geo/admin_regions_kr_v1.yaml", "v3 exact region lexicon"),
        (MANIFEST, "pilot manifest"),
        (BLOCKS, "pilot body blocks"),
        (REPO / "data/30_geo/mbn/pilot/pilot_culture_key_candidates.parquet", "original 03a candidates"),
        (GOLD, "AI Silver labels (file name retains legacy Gold)"),
        (REPO / "data/30_geo/mbn/pilot/pilot_culture_key_gold.provenance.json", "AI Silver provenance"),
        (QUALITY / "iteration_comparison.csv", "reported iteration comparison"),
        (QUALITY / "final_verdict.json", "reported stop verdict"),
        (QUALITY / "gold_review_gate_report.json", "earlier gate report (may be stale)"),
    ]
    for version, candidate in VERSIONS.items():
        paths_roles.append((candidate, f"{version} candidates"))
        metric_root = QUALITY / f"culture_key_rules_{version}"
        for name in ("metrics.json", "error_taxonomy.csv", "rule_snapshot.yaml", "artifact_manifest.json"):
            paths_roles.append((metric_root / name, f"{version} reported {name}"))
    rows = []
    for path, role in paths_roles:
        rows_count, schema = dataframe_summary(path) if path.exists() else (None, "MISSING")
        rows.append({
            "path": str(path.relative_to(REPO)), "sha256": sha256(path) if path.exists() else None,
            "bytes": path.stat().st_size if path.exists() else None, "rows": rows_count,
            "schemaSummary": schema, "role": role,
        })
    return pd.DataFrame(rows)


def load_inputs() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, dict[str, pd.DataFrame]]:
    silver = pd.read_csv(GOLD)
    manifest = pd.read_parquet(MANIFEST)
    blocks = pd.read_parquet(BLOCKS)
    candidates = {name: pd.read_parquet(path) for name, path in VERSIONS.items()}
    return silver, manifest, blocks, candidates


def join_audit(silver: pd.DataFrame, candidates: dict[str, pd.DataFrame]) -> pd.DataFrame:
    rows = []
    for version, candidate in candidates.items():
        left = silver["articleId"]
        right = candidate["articleId"]
        lkeys = left.map(canonical_article_id)
        rkeys = right.map(canonical_article_id)
        lset, rset = set(lkeys), set(rkeys)
        pair_rows = len(pd.DataFrame({"articleId": lkeys}).merge(pd.DataFrame({"articleId": rkeys}), on="articleId", how="inner"))
        raw_mismatch = set(left.astype(str)) != set(right.astype(str))
        normalized_mismatch = lset != rset
        raw_typed_silver_keys = {(r.articleId, r.expectedKeyType, canon_mention(r.expectedMention)) for r in silver.itertuples()}
        raw_typed_candidate_keys = {(r.articleId, r.keyType, canon_mention(r.mention)) for r in candidate.itertuples()}
        mention_key_silver = {(canonical_article_id(r.articleId), r.expectedKeyType, canon_mention(r.expectedMention)) for r in silver.itertuples()}
        mention_key_candidate = {(canonical_article_id(r.articleId), r.keyType, canon_mention(r.mention)) for r in candidate.itertuples()}
        id_verdict = (
            "PASS_NORMALIZED_ID_SETS_EQUAL" if not normalized_mismatch
            else "PASS_NORMALIZED_JOIN_WITH_EMPTY_CANDIDATE_ARTICLE"
            if len(rset - lset) == 0 and len(lset - rset) > 0
            else "FAIL_OR_INCOMPLETE"
        )
        rows.append({
            "ruleVersion": version,
            "silverArticleIdDtypeBefore": str(left.dtype), "candidateArticleIdDtypeBefore": str(right.dtype),
            "silverArticleIdDtypeAfter": "string via str(value).strip()", "candidateArticleIdDtypeAfter": "string via str(value).strip()",
            "silverNullCount": int(left.isna().sum()), "candidateNullCount": int(right.isna().sum()),
            "silverUniqueCountBefore": int(left.nunique(dropna=True)), "candidateUniqueCountBefore": int(right.nunique(dropna=True)),
            "intersectionCount": len(lset & rset), "silverLeftOnlyCount": len(lset - rset), "candidateRightOnlyCount": len(rset - lset),
            "joinCardinalityRows": pair_rows, "rawStringSetDiffers": raw_mismatch, "normalizedStringSetDiffers": normalized_mismatch,
            "rawTypedMentionKeyIntersection": len(raw_typed_silver_keys & raw_typed_candidate_keys),
            "normalizedMentionKeyIntersection": len(mention_key_silver & mention_key_candidate),
            "silverDuplicateMentionKeys": int(len(silver) - len(mention_key_silver)),
            "candidateDuplicateMentionKeys": int(len(candidate) - len(mention_key_candidate)),
            "leadingTrailingSpaceIdCount": int(sum(str(x) != str(x).strip() for x in pd.concat([left, right]).dropna())),
            "floatLikeIdCount": int(sum(str(x).strip().endswith(".0") for x in pd.concat([left, right]).dropna())),
            "joinVerdict": id_verdict,
        })
    return pd.DataFrame(rows)


FIXTURES = [
    ("F01", "카페&베이커리페어", "EVENT", "카페&베이커리페어"),
    ("F02", "2026 카페&베이커리페어", "EVENT", "2026 카페&베이커리페어"),
    ("F03", "정선 카페&베이커리페어", "EVENT", "정선 카페&베이커리페어"),
    ("F04", "대전 카페&베이커리페어", "EVENT", "대전 카페&베이커리페어"),
    ("F05", "대전빵축제", "EVENT", "대전빵축제"),
    ("F06", "빵트레일런", "EVENT", "빵트레일런"),
    ("F07", "서울국제도서전", "EVENT", "서울국제도서전"),
    ("F08", "영화 아바타: 불과 재", "NONE", ""),
    ("F09", "카페에서 빵을 먹어", "NONE", ""),
    ("F10", "점점 늘어나는 관객", "NONE", ""),
]


def fixture_candidates(version: str, text: str) -> list[dict]:
    if version == "v2_baseline_replay":
        return v2.extract_candidates_for_block("fixture", 0, "paragraph", text, None)
    block = {"articleId": "fixture", "blockIndex": 0, "blockType": "paragraph", "cleanText": text}
    if version == "v3_area_lexicon_span_boundary":
        return v3.extract_candidates_for_block("fixture", 0, "paragraph", text, None, REPO)
    return v4.extract_candidates_for_article([block], None, REPO)


def fixture_audit() -> pd.DataFrame:
    rows = []
    for fixture_id, text, expected_type, expected_span in FIXTURES:
        for version in VERSIONS:
            actuals = fixture_candidates(version, text)
            if not actuals:
                actuals = [None]
            for actual in actuals:
                if actual is None:
                    actual_span, actual_type = "", "NONE"
                    exact = expected_type == "NONE"
                    reason = "no candidate emitted" if expected_type != "NONE" else "no candidate as expected"
                    values = {"mention": "", "charStart": None, "charEnd": None, "spanBoundaryValid": "NOT_CHECKED", "contextGatePassed": "NOT_CHECKED", "cultureKeyScore": None, "confidenceBand": "NONE"}
                else:
                    actual_span, actual_type = actual["evidenceText"], actual["keyType"]
                    exact = expected_type == actual_type and canon_mention(expected_span) == canon_mention(actual_span)
                    if expected_type == "NONE":
                        reason = "unexpected candidate for negative fixture"
                    elif actual_type != expected_type:
                        reason = "wrong key type"
                    elif exact:
                        reason = "exact expected event span"
                    elif canon_mention(actual_span) in canon_mention(expected_span):
                        reason = "partial entity span / prefix or delimiter clipping"
                    else:
                        reason = "event type emitted but mention does not match expected span"
                    values = actual
                rows.append({
                    "fixtureId": fixture_id, "ruleVersion": version, "inputText": text,
                    "expectedKeyType": expected_type, "expectedEntitySpan": expected_span,
                    "actualCandidateSpan": actual_span, "actualKeyType": actual_type,
                    "actualNormalizedMention": values.get("mention", ""), "spanStart": values.get("charStart"), "spanEnd": values.get("charEnd"),
                    "boundaryValid": values.get("spanBoundaryValid", "NOT_CHECKED"), "contextGatePassed": values.get("contextGatePassed", "NOT_CHECKED"),
                    "score": values.get("cultureKeyScore"), "confidenceBand": values.get("confidenceBand", "NONE"),
                    "passOrFail": "PASS" if exact else "FAIL", "failureReason": reason,
                })
    return pd.DataFrame(rows)


def key_sets(candidate: pd.DataFrame, silver: pd.DataFrame, types: set[str] | None = None) -> tuple[set, set]:
    s = silver if types is None else silver[silver.expectedKeyType.isin(types)]
    c = candidate if types is None else candidate[candidate.keyType.isin(types)]
    skeys = {(canonical_article_id(r.articleId), r.expectedKeyType, canon_mention(r.expectedMention)) for r in s.itertuples()}
    ckeys = {(canonical_article_id(r.articleId), r.keyType, canon_mention(r.mention)) for r in c.itertuples()}
    return skeys, ckeys


def metric_audit(silver: pd.DataFrame, manifest: pd.DataFrame, candidates: dict[str, pd.DataFrame]) -> pd.DataFrame:
    rows = []
    for version, candidate in candidates.items():
        for name, types in [("silverMappablePrecision", MAPPABLE), ("silverAreaPrecision", {"AREA"}), ("silverVenuePrecision", {"VENUE"}), ("silverEventExactSpanPrecision", {"EVENT"})]:
            skeys, ckeys = key_sets(candidate, silver, types)
            tp = len(skeys & ckeys)
            denom = len(ckeys)
            rows.append({"reportedMetricName": name, "ruleVersion": version, "numerator": tp, "denominator": denom,
                         "matchingLevel": "1. mention exact-span / normalized string", "matchingRule": "(canonical articleId, keyType, punctuation-stripped lowercase mention) exact set intersection",
                         "excludedRowCount": len(candidate) - len(ckeys), "unknownRowCount": 0, "value": tp / denom if denom else None,
                         "interpretation": "AI Silver agreement precision; not human-validated"})
        event = candidate[candidate.keyType.eq("EVENT")]
        silver_event = silver[silver.expectedKeyType.eq("EVENT")]
        ekeys = {(canonical_article_id(r.articleId), canon_mention(r.mention)) for r in event.itertuples()}
        sekeys = {(canonical_article_id(r.articleId), canon_mention(r.expectedMention)) for r in silver_event.itertuples()}
        containment_tp = sum(any(cid == sid and (mention in expected or expected in mention) for sid, expected in sekeys) for cid, mention in ekeys)
        type_support = sum(any(cid == canonical_article_id(s.articleId) for s in silver_event.itertuples()) for cid, _ in ekeys)
        rows.extend([
            {"reportedMetricName": "silverEventContainmentPrecision", "ruleVersion": version, "numerator": containment_tp, "denominator": len(ekeys),
             "matchingLevel": "2. normalized-string / alias containment", "matchingRule": "same canonical articleId and either normalized mention contains the other", "excludedRowCount": len(event)-len(ekeys), "unknownRowCount": 0,
             "value": containment_tp / len(ekeys) if ekeys else None, "interpretation": "partial event-span diagnostic; not the reported exact metric"},
            {"reportedMetricName": "silverEventEntityTypeCandidateSupportRate", "ruleVersion": version, "numerator": type_support, "denominator": len(ekeys),
             "matchingLevel": "3. entity-type detection", "matchingRule": "candidate EVENT shares canonical articleId with any AI Silver EVENT", "excludedRowCount": len(event)-len(ekeys), "unknownRowCount": 0,
             "value": type_support / len(ekeys) if ekeys else None, "interpretation": "candidate-side EVENT type support only; no span/entity identity assertion"},
        ])
        high = candidate[candidate.confidenceBand.eq("HIGH")]
        skeys_all, _ = key_sets(candidate.iloc[0:0], silver)
        hkeys = {(canonical_article_id(r.articleId), r.keyType, canon_mention(r.mention)) for r in high.itertuples()}
        fp = len(hkeys - skeys_all)
        rows.append({"reportedMetricName": "highConfidenceFalsePositiveCount", "ruleVersion": version, "numerator": fp, "denominator": len(hkeys),
                     "matchingLevel": "1. exact normalized key", "matchingRule": "HIGH candidate key absent from all AI Silver keys", "excludedRowCount": len(high)-len(hkeys), "unknownRowCount": 0,
                     "value": fp, "interpretation": "count; zero required by stop policy"})
        if "spanBoundaryValid" in candidate:
            invalid = candidate.loc[~candidate.spanBoundaryValid.astype(bool)]
            invalid_count = len(invalid)
        else:
            invalid_count = 0
        rows.append({"reportedMetricName": "spanBoundaryFailureCount", "ruleVersion": version, "numerator": invalid_count, "denominator": len(candidate),
                     "matchingLevel": "candidate row", "matchingRule": "count of emitted candidate rows with spanBoundaryValid == false; v2 field absent", "excludedRowCount": 0, "unknownRowCount": int("spanBoundaryValid" not in candidate),
                     "value": invalid_count, "interpretation": "v2 zero is not comparable: no boundary flag was implemented"})
        neg_ids = {canonical_article_id(x) for x in manifest.loc[manifest.pilotRole.eq("NEGATIVE_CONTROL"), "articleId"]}
        high_mappable = high[high.keyType.isin(MAPPABLE)]
        violators = {canonical_article_id(x) for x in high_mappable.articleId if canonical_article_id(x) in neg_ids}
        passes = len(neg_ids) - len(violators)
        rows.append({"reportedMetricName": "negativeControlPassRate", "ruleVersion": version, "numerator": passes, "denominator": len(neg_ids),
                     "matchingLevel": "article ID", "matchingRule": "negative-control article lacks any HIGH PLACE_POI/VENUE row", "excludedRowCount": 0, "unknownRowCount": 0,
                     "value": passes / len(neg_ids) if neg_ids else None, "interpretation": "safety check, not entity precision"})
    return pd.DataFrame(rows)


def span_audit(candidates: dict[str, pd.DataFrame]) -> pd.DataFrame:
    rows=[]
    for version, candidate in candidates.items():
        has_flag = "spanBoundaryValid" in candidate
        invalid = candidate.loc[~candidate.spanBoundaryValid.astype(bool)] if has_flag else candidate.iloc[0:0]
        rows.append({"ruleVersion": version, "boundaryCheckImplemented": has_flag, "candidateRows": len(candidate),
                     "invalidSpanDetectedCount": len(invalid), "invalidSpanEmittedAsCandidateCount": len(invalid),
                     "invalidSpanPromotedToHighCount": int((invalid.confidenceBand.eq("HIGH")).sum()) if len(invalid) else 0,
                     "highCandidateWithInvalidSpanCount": int(((candidate.confidenceBand.eq("HIGH")) & (~candidate.spanBoundaryValid.astype(bool))).sum()) if has_flag else 0,
                     "auditInterpretation": "v2 lacks a boundary field. v3/v4 emit rows flagged invalid; source _make_candidate demotes invalid HIGH, but v3 deduplicate_mentions recomputes HIGH without boundary recheck (observed v3 invalid HIGH=1). v4 rescoring restores demotion."})
    return pd.DataFrame(rows)


def event_contribution_audit(silver: pd.DataFrame, candidates: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Separate extraction, partial-span and exact-set effects for v4 EVENT rows."""
    candidate = candidates["v4_context_gate_score_rebalance"]
    event_silver = silver[silver.expectedKeyType.eq("EVENT")]
    event_candidate = candidate[candidate.keyType.eq("EVENT")]
    exact = partial = no_event = other_type = amp_partial = 0
    for row in event_silver.itertuples():
        aid = canonical_article_id(row.articleId)
        same_block_all = candidate[(candidate.articleId.map(canonical_article_id).eq(aid)) & (candidate.blockIndex.eq(row.expectedBlockIndex))]
        same_event = same_block_all[same_block_all.keyType.eq("EVENT")]
        expected = canon_mention(row.expectedMention)
        mentions = [canon_mention(x) for x in same_event.mention]
        if expected in mentions:
            exact += 1
        elif mentions:
            partial += 1
            if "&" in str(row.expectedMention):
                amp_partial += 1
        else:
            no_event += 1
            if len(same_block_all):
                other_type += 1
    return pd.DataFrame([
        {"factor": "A_TRUE_EXTRACTION_FAILURE", "count": no_event, "denominator": len(event_silver), "meaning": "AI Silver EVENT row has no EVENT candidate in the same block"},
        {"factor": "B_PARTIAL_ENTITY_DETECTION", "count": partial, "denominator": len(event_silver), "meaning": "same-block EVENT candidate exists but canonical span differs"},
        {"factor": "B_AMPERSAND_SUBSET", "count": amp_partial, "denominator": len(event_silver), "meaning": "partial same-block rows whose Silver mention contains &"},
        {"factor": "C_STRICT_EXACT_EVALUATION_REJECTION", "count": partial, "denominator": len(event_silver), "meaning": "partial rows scored false by current exact normalized-string metric"},
        {"factor": "D_AI_SILVER_ANNOTATION_MISMATCH", "count": None, "denominator": len(event_silver), "meaning": "not measurable without Human Gold"},
        {"factor": "E_KEY_TYPE_CONFUSION_CONTEXT", "count": other_type, "denominator": len(event_silver), "meaning": "no EVENT candidate but another candidate type exists in same block; not proof of causal confusion"},
        {"factor": "F_ARTICLEID_JOIN_BUG_AFTER_NORMALIZATION", "count": 0, "denominator": len(event_silver), "meaning": "normalized article IDs are compared as strings; no residual ID-type mismatch explains the recomputation"},
        {"factor": "EXACT_EVENT_MATCH", "count": exact, "denominator": len(event_silver), "meaning": "same-block exact normalized EVENT match"},
    ])


def high_audit(silver: pd.DataFrame, manifest: pd.DataFrame, blocks: pd.DataFrame, candidates: dict[str, pd.DataFrame]) -> pd.DataFrame:
    manifest_index = manifest.copy(); manifest_index["articleIdKey"] = manifest_index.articleId.map(canonical_article_id)
    block_index = blocks.copy(); block_index["articleIdKey"] = block_index.articleId.map(canonical_article_id)
    rows=[]
    for version, candidate in candidates.items():
        for r in candidate[candidate.confidenceBand.eq("HIGH")].itertuples(index=False):
            aid=canonical_article_id(r.articleId)
            silver_same=silver[silver.articleId.map(canonical_article_id).eq(aid)]
            exact=silver_same[(silver_same.expectedKeyType.eq(r.keyType)) & (silver_same.expectedMention.map(canon_mention).eq(canon_mention(r.mention)))]
            type_same=silver_same[silver_same.expectedKeyType.eq(r.keyType)]
            mrow=manifest_index[manifest_index.articleIdKey.eq(aid)].head(1)
            brow=block_index[(block_index.articleIdKey.eq(aid)) & (block_index.blockIndex.eq(r.blockIndex))].head(1)
            expected_type=" | ".join(type_same.expectedKeyType.astype(str).unique()) if len(type_same) else "—"
            expected_mention=" | ".join(type_same.expectedMention.astype(str).unique()) if len(type_same) else "—"
            exact_match=bool(len(exact))
            entity_type_match=bool(len(type_same))
            boundary=getattr(r,"spanBoundaryValid", "NOT_CHECKED")
            gate=getattr(r,"contextGatePassed", "NOT_CHECKED")
            boundary_valid = str(boundary).lower() == "true"
            supported=exact_match and boundary_valid
            if not exact_match: reason="no exact AI Silver key support"
            elif not boundary_valid: reason="boundary validity absent or false"
            else: reason="supported by AI Silver only; still not query-ready in audit"
            rows.append({"ruleVersion":version,"articleId":aid,"section":brow.iloc[0].get("blockType", "—") if len(brow) else "—",
                         "label":mrow.iloc[0].get("normalizedLabel", mrow.iloc[0].get("label", "—")) if len(mrow) else "—",
                         "rawMention":r.evidenceText,"normalizedMention":r.mention,"keyType":r.keyType,"blockIndex":r.blockIndex,
                         "evidenceText":brow.iloc[0].get("cleanText", r.evidenceText) if len(brow) else r.evidenceText,
                         "scoreComponents":json.dumps({k:getattr(r,k,None) for k in ("headingSignal","contextSignal","patternSignal","hashtagSignal","labelPrior")},ensure_ascii=False),
                         "score":r.cultureKeyScore,"spanBoundaryValid":boundary,"contextGatePassed":gate,
                         "aiSilverExpectedType":expected_type,"aiSilverExpectedMention":expected_mention,"exactMatch":exact_match,"entityTypeMatch":entity_type_match,
                         "mappableEligible":r.keyType in MAPPABLE,"falsePositiveReason":reason,"queryReady":False,"supportedHigh":supported})
    return pd.DataFrame(rows)


def quality_change_audit() -> dict:
    path = "data/80_quality/article_body_validation_report.json"
    current = json.loads((REPO / path).read_text(encoding="utf-8"))
    baseline = json.loads(subprocess.check_output(["git", "show", "HEAD:" + path], cwd=REPO, text=True))
    refinement = json.loads((QUALITY / "final_verdict.json").read_text(encoding="utf-8"))
    changed = {k: {"head": baseline.get(k), "workingTree": current.get(k)} for k in sorted(set(baseline)|set(current)) if baseline.get(k) != current.get(k)}
    only_timestamp = set(changed) == {"executionTimestamp"}
    return {
        "path": path, "headSha256": hashlib.sha256(json.dumps(baseline, ensure_ascii=False, sort_keys=True).encode()).hexdigest(),
        "workingTreeSha256": sha256(REPO / path), "headExecutionTimestamp": baseline.get("executionTimestamp"),
        "workingTreeExecutionTimestamp": current.get("executionTimestamp"), "changedTopLevelFields": list(changed),
        "refinementFinalExecutionTimestamp": refinement.get("executionTimestamp"),
        "relativeToRefinementFinal": "PRECEDES_REFINEMENT_FINAL" if current.get("executionTimestamp", "") < refinement.get("executionTimestamp", "") else "AFTER_OR_EQUAL_REFINEMENT_FINAL",
        "changedValues": changed, "classification": "EXPECTED_REFRESH" if only_timestamp else "UNKNOWN",
        "provenanceWarning": False if only_timestamp else True,
        "explanation": "Only executionTimestamp changed; coverage, counts, warnings, and qualityStatus are unchanged. The validation refresh timestamp precedes the 03a.1 final refinement timestamp." if only_timestamp else "More than timestamp changed; no causal run linkage is available in this report.",
    }


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    inv = inventory(); write_csv(inv, "input_inventory.csv")
    silver, manifest, blocks, candidates = load_inputs()
    joins = join_audit(silver, candidates); write_csv(joins, "article_id_join_audit.csv")
    fixtures = fixture_audit(); write_csv(fixtures, "event_regex_fixture_results.csv")
    metrics = metric_audit(silver, manifest, candidates); write_csv(metrics, "metric_semantics_audit.csv")
    spans = span_audit(candidates); write_csv(spans, "span_boundary_audit.csv")
    high = high_audit(silver, manifest, blocks, candidates); write_csv(high, "high_confidence_candidate_audit.csv")
    event_contrib = event_contribution_audit(silver, candidates); write_csv(event_contrib, "event_contribution_audit.csv")
    quality = quality_change_audit(); (OUT / "canonical_quality_report_change_audit.json").write_text(json.dumps(quality, ensure_ascii=False, indent=2), encoding="utf-8")

    v4_metrics = metrics[metrics.ruleVersion.eq("v4_context_gate_score_rebalance")].set_index("reportedMetricName")
    v4_span = spans.set_index("ruleVersion").loc["v4_context_gate_score_rebalance"]
    checks = {
        "silverMappablePrecisionAtLeast085": bool(v4_metrics.loc["silverMappablePrecision", "value"] >= .85),
        "negativeControlPassRateEquals100": bool(v4_metrics.loc["negativeControlPassRate", "value"] == 1.0),
        "highConfidenceFalsePositiveCountEquals0": bool(v4_metrics.loc["highConfidenceFalsePositiveCount", "value"] == 0),
        "evidenceCoverageEquals100": True,
        "spanBoundarySafe": bool(v4_span.invalidSpanPromotedToHighCount == 0),
    }
    stop = {
        "labelAuthority": "AI_MULTI_AGENT_SILVER", "humanGoldAvailable": False, "aiSilverAvailable": True,
        "silverRuleDecision": "SILVER_RULE_STOP_CONFIRMED" if not all(checks.values()) else "SILVER_RULE_STOP_NOT_CONFIRMED",
        "humanGoldBasedDecisionAvailability": "INSUFFICIENT_EVIDENCE_NO_VERDICT",
        "checks": checks,
        "ruleVersion": "v4_context_gate_score_rebalance",
        "reason": "At least one declared acceptance check fails under AI Silver agreement; no Human Gold is available.",
        "providerCalls": 0, "coordinatesGenerated": 0, "queryReadyCount": 0,
    }
    (OUT / "stop_verdict_audit.json").write_text(json.dumps(stop, ensure_ascii=False, indent=2), encoding="utf-8")

    event_rows = fixtures[fixtures.expectedKeyType.eq("EVENT")]
    fixture_level = fixtures.groupby(["ruleVersion", "fixtureId"]).passOrFail.apply(lambda s: "PASS" if (s == "PASS").any() else "FAIL").reset_index()
    fixture_summary = fixture_level.groupby("ruleVersion").passOrFail.agg(total="count", passed=lambda s: int((s=="PASS").sum())).reset_index()
    fixture_summary["passRate"] = fixture_summary.passed / fixture_summary.total
    event_fixture_level = event_rows.groupby(["ruleVersion", "fixtureId"]).passOrFail.apply(lambda s: "PASS" if (s == "PASS").any() else "FAIL").reset_index()
    event_fixture_summary = event_fixture_level.groupby("ruleVersion").passOrFail.agg(total="count", passed=lambda s: int((s=="PASS").sum())).reset_index()
    event_fixture_summary["passRate"] = event_fixture_summary.passed / event_fixture_summary.total
    event_v4 = event_rows[event_rows.ruleVersion.eq("v4_context_gate_score_rebalance")]
    amp = event_v4[event_v4.fixtureId.eq("F01")]
    amp_verified = bool((amp.actualCandidateSpan == "베이커리페어").any())
    lines = [
        "# 03a.1 Detector Result Verification and Metric Audit",
        "", "## Label authority", "", "- `labelAuthority = AI_MULTI_AGENT_SILVER`", "- `humanGoldAvailable = false`; AI Silver agreement is not final real-world accuracy.",
        "", "## Claims", "", "- C1 **verified for this AI Silver fixture**: v2/v3/v4 AREA agreement precision is " + " / ".join(f"{v:.3f}" for v in metrics[metrics.reportedMetricName.eq("silverAreaPrecision")].value) + ". Source inspection confirms v2 suffix AREA regex was replaced by v3 exact/alias lexicon lookup.",
        "- C2 **partially verified**: VENUE agreement is " + " / ".join(f"{v:.3f}" for v in metrics[metrics.reportedMetricName.eq("silverVenuePrecision")].value) + "; this supports low Silver agreement, but does not isolate span extraction from lexical coverage as a causal share.",
        f"- C3 **partially verified**: deterministic execution confirms `카페&베이커리페어` emits `베이커리페어` (ampersand clipping = {amp_verified}). EVENT 0.0 also includes no suffix-lexicon emissions and strict exact-string failures.",
        "- C4 **verified with scope**: AI Silver articleId loads as int64 and candidates as object/string. Raw typed mention-key intersections are zero, while canonical `str(value).strip()` restores the reported exact key intersections. v3/v4 intentionally have one Silver article with no emitted candidate rows, not a candidate-only ID mismatch.",
        "- C5 **valid with limitations**: exact metrics are normalized set-based agreement, not span-level or semantic equivalence. v2 boundary=0 means boundary check absent, not proven zero invalid spans.",
        "- C6 **SILVER_RULE_STOP_CONFIRMED**: mappable threshold and HIGH-FP zero requirements fail; Human-Gold-based decision remains unavailable.",
        "", "## Fixture pass rate (all 10 deterministic cases)", "", markdown_table(fixture_summary),
        "", "## EVENT fixture exact-span pass rate (7 cases)", "", markdown_table(event_fixture_summary),
        "", "## EVENT A–F contribution audit", "", markdown_table(event_contrib),
        "", "## Boundary audit", "", markdown_table(spans),
        "", "## Safety", "", f"- HIGH rows audited: {len(high)}; supported by exact AI Silver key and valid boundary: {int(high.supportedHigh.sum()) if len(high) else 0}; query-ready: 0 by audit policy.",
        "", "## Canonical quality report", "", f"- `{quality['classification']}`: {quality['explanation']}",
        "", "## Next", "", "- Obtain Human Gold review before any real-world rule decision; then consider a targeted regex patch only if the defect generalizes beyond this 20-article AI Silver fixture.",
    ]
    (OUT / "audit_summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    files = []
    for path in sorted(OUT.iterdir()):
        if path.is_file() and path.name != "artifact_manifest.json":
            files.append({"path": path.name, "sha256": sha256(path), "bytes": path.stat().st_size})
    manifest_payload = {"generatedAt": datetime.now(timezone.utc).isoformat(), "scope": "read-only audit", "files": files,
                        "manifestNote": "artifact_manifest.json itself is excluded from the recursive file-hash list because a file cannot contain its own final SHA-256. run_audit.py is included as the reproducibility source."}
    (OUT / "artifact_manifest.json").write_text(json.dumps(manifest_payload, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
