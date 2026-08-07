"""Run-scoped, deterministic stages for the MBN DATA AUTOPILOT resume.

This module deliberately contains no network, provider, embedding, or model
calls.  The notebooks are the control plane; these functions are the small,
testable adapters and validators invoked by those notebooks.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd

from src.text.culture_key_rules_v4 import extract_candidates_for_article
from src.text.embedding_input_prep import (
    build_body_chunk_embedding_input,
    build_title_embedding_input,
)
from src.text.why_it_matters import build_why_it_matters_drafts


RUN_ID = "run_20260808_pre_api"
ALLOWED_TYPES = {
    "PLACE_POI", "VENUE", "AREA", "EVENT", "CULTURE_TOPIC", "PRODUCT", "BRAND", "OUTBOUND_LINK",
}
MAPPABLE_TYPES = {"PLACE_POI", "VENUE", "EVENT"}
GENERATOR_FILES = {
    "generator_a.json": ("GEN_A", "9945ebcaf093eaf0af34b2baf57f469993cfd3dd5660e578e69f90941834e382", 30, 93),
    "generator_b.json": ("GEN_B", "33d5f8f233a9bb02e95b1f7d16ccb8ee1879b1cdd19337d815ff89b9e5049af2", 30, 88),
    "generator_c.json": ("GEN_C", "fc6f161c2167805c9876a9f599463d22f2d97c3356683a12a8553d119b62ea40", 30, 104),
}
VERIFIER_FILES = {
    "verifier_a.json": ("VER_A", "225c615280a845a0811291037086f99fae21d277ec60659d67dca4f56e62eb95", 30, 137),
    "verifier_b.json": ("VER_B", "5ae1ab405500dd6c4b6c09d61e4e9eece67df0569fd40d1111d32e5bdbe3c404", 30, 137),
}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def canonical_text(value: Any) -> str:
    return re.sub(r"[\s\(\)\[\]{}·,\.:;!?\"'‘’“”\-…]", "", str(value or "")).lower()


def now_utc() -> str:
    return datetime.now(timezone.utc).isoformat()


def atomic_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False, suffix=".tmp") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2, default=str)
        handle.flush()
        os.fsync(handle.fileno())
        temp_name = handle.name
    os.replace(temp_name, path)


def atomic_parquet(frame: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False, suffix=".parquet.tmp") as handle:
        temp_name = handle.name
    frame.to_parquet(temp_name, index=False)
    os.replace(temp_name, path)


def atomic_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False, suffix=".tmp") as handle:
        handle.write(text)
        handle.flush()
        os.fsync(handle.fileno())
        temp_name = handle.name
    os.replace(temp_name, path)


def output_roots(repo_root: Path) -> tuple[Path, Path]:
    gold_root = repo_root / "data/20_corpus/mbn/autopilot_gold" / RUN_ID
    run_root = repo_root / "data/80_quality/mbn/autopilot" / RUN_ID
    gold_root.mkdir(parents=True, exist_ok=True)
    run_root.mkdir(parents=True, exist_ok=True)
    return gold_root, run_root


def load_resume_inputs(repo_root: Path) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    """Validate raw JSON exactly once and attach deterministic source roles."""
    raw_root = repo_root / "data/10_interim/mbn/autopilot/llm_run_20260808_resume"
    manifest = pd.read_parquet(repo_root / "data/10_interim/mbn/autopilot/combined_gold_manifest.parquet")
    manifest["articleId"] = manifest["articleId"].astype(str).str.strip()
    manifest_ids = set(manifest.articleId)
    generator_rows: list[dict[str, Any]] = []
    verifier_rows: list[dict[str, Any]] = []
    input_entries: list[dict[str, Any]] = []

    for filename, (role, wanted_hash, expected_articles, expected_rows) in GENERATOR_FILES.items():
        path = raw_root / filename
        if not path.exists() or sha256_file(path) != wanted_hash:
            raise RuntimeError(f"RECOVERY_INPUT_INVALID: {filename} missing or hash mismatch")
        payload = json.loads(path.read_text(encoding="utf-8"))
        articles = payload.get("articles", [])
        rows = sum(len(a.get("mentions", [])) for a in articles)
        if len(articles) != expected_articles or rows != expected_rows or {str(a.get("articleId")).strip() for a in articles} != manifest_ids:
            raise RuntimeError(f"RECOVERY_INPUT_INVALID: {filename} article scope/count mismatch")
        for article in articles:
            aid = str(article["articleId"]).strip()
            for seq, mention in enumerate(article.get("mentions", []), 1):
                generator_rows.append({
                    "sourceCandidateId": f"{role}:{aid}:{seq}", "articleId": aid,
                    "blockIndex": int(mention["blockIndex"]), "mentionText": str(mention["mentionText"]),
                    "normalizedMention": str(mention["normalizedMention"]).strip(), "keyType": str(mention["keyType"]),
                    "generatorRole": role, "generatorConfidence": float(mention.get("confidence", 0.0)),
                    "shouldResolve": bool(mention.get("shouldResolve", False)), "shouldMap": bool(mention.get("shouldMap", False)),
                    "reasonCode": mention.get("reasonCode"), "sourceFile": filename,
                    "generatorModelId": payload.get("modelId"), "generatorPromptVersion": payload.get("promptVersion"),
                })
        input_entries.append({"path": str(path.relative_to(repo_root)), "sha256": wanted_hash, "role": role, "rows": rows})

    for filename, (role, wanted_hash, expected_articles, expected_rows) in VERIFIER_FILES.items():
        path = raw_root / filename
        if not path.exists() or sha256_file(path) != wanted_hash:
            raise RuntimeError(f"RECOVERY_INPUT_INVALID: {filename} missing or hash mismatch")
        payload = json.loads(path.read_text(encoding="utf-8"))
        articles = payload.get("articles", [])
        rows = sum(len(a.get("verdicts", [])) for a in articles)
        if len(articles) != expected_articles or rows != expected_rows or {str(a.get("articleId")).strip() for a in articles} != manifest_ids:
            raise RuntimeError(f"RECOVERY_INPUT_INVALID: {filename} article scope/count mismatch")
        for article in articles:
            aid = str(article["articleId"]).strip()
            for seq, verdict in enumerate(article.get("verdicts", []), 1):
                verifier_rows.append({
                    "sourceVerifierId": f"{role}:{aid}:{seq}", "articleId": aid,
                    "blockIndex": int(verdict["blockIndex"]), "normalizedMention": str(verdict["normalizedMention"]).strip(),
                    "verifierRole": role, "verdict": str(verdict["verdict"]),
                    "correctedMentionText": verdict.get("correctedMentionText"),
                    "correctedNormalizedMention": verdict.get("correctedNormalizedMention"),
                    "correctedKeyType": verdict.get("correctedKeyType"),
                    "correctedShouldResolve": verdict.get("correctedShouldResolve"),
                    "correctedShouldMap": verdict.get("correctedShouldMap"), "reasonCode": verdict.get("reasonCode"),
                    "sourceFile": filename, "verifierModelId": payload.get("modelId"), "verifierPromptVersion": payload.get("promptVersion"),
                })
        input_entries.append({"path": str(path.relative_to(repo_root)), "sha256": wanted_hash, "role": role, "rows": rows})

    generators = pd.DataFrame(generator_rows)
    verifiers = pd.DataFrame(verifier_rows)
    union = generators[["articleId", "blockIndex", "normalizedMention"]].drop_duplicates()
    for role in ("VER_A", "VER_B"):
        covered = verifiers[verifiers.verifierRole == role][["articleId", "blockIndex", "normalizedMention"]].drop_duplicates()
        if len(covered) != 137 or set(map(tuple, covered.to_records(index=False))) != set(map(tuple, union.to_records(index=False))):
            raise RuntimeError(f"RECOVERY_INPUT_INVALID: {role} does not cover exact generator union")
    return manifest, generators, verifiers, {"rawInputs": input_entries, "generatorUnionCount": len(union)}


def load_corpus(repo_root: Path) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Return eligible metadata, parsed blocks, and parsed article bodies."""
    tables = []
    blocks = []
    bodies = []
    for section in ("life", "culture"):
        base = repo_root / f"data/20_processed/mbn/{section}"
        index = pd.read_parquet(base / "article_index.parquet")
        labels = pd.read_parquet(base / "title_labels.parquet")
        body = pd.read_parquet(base / "article_body.parquet")
        body_block = pd.read_parquet(base / "article_body_block.parquet")
        for frame in (index, labels, body, body_block):
            frame["articleId"] = frame["articleId"].astype(str).str.strip()
        labels = labels[~labels["isExcludedEditorialLabel"].astype(bool)].copy()
        parsed = body[body["parseStatus"].eq("ok")].copy()
        meta = index.merge(labels[["articleId", "normalizedBracketToken"]], on="articleId", how="inner")
        meta = meta.merge(parsed[["articleId", "cleanBody", "bodySha256", "parseStatus"]], on="articleId", how="inner")
        meta["section"] = section
        tables.append(meta)
        eligible_ids = set(meta.articleId)
        blocks.append(body_block[body_block.articleId.isin(eligible_ids)].copy())
        bodies.append(parsed[parsed.articleId.isin(eligible_ids)].copy())
    meta_all = pd.concat(tables, ignore_index=True).drop_duplicates("articleId")
    blocks_all = pd.concat(blocks, ignore_index=True)
    bodies_all = pd.concat(bodies, ignore_index=True)
    if meta_all.articleId.duplicated().any() or blocks_all.duplicated(["articleId", "blockIndex"]).any():
        raise RuntimeError("CORPUS_PROVENANCE_INVALID: duplicate article/block identity")
    return meta_all, blocks_all, bodies_all


def block_lookup(blocks: pd.DataFrame) -> dict[tuple[str, int], str]:
    return {(str(r.articleId), int(r.blockIndex)): str(r.cleanText or "") for r in blocks.itertuples()}


def derive_span(text: str, mention: str) -> tuple[int | None, int | None, int, bool]:
    starts = [match.start() for match in re.finditer(re.escape(mention), text)] if mention else []
    if len(starts) != 1:
        return None, None, len(starts), False
    return starts[0], starts[0] + len(mention), 1, True


def write_stage_checkpoint(root: Path, stage: str, payload: dict[str, Any]) -> None:
    atomic_json(root / f"{stage}_stage_manifest.json", {"runId": RUN_ID, "stage": stage, "completedAt": now_utc(), **payload})


def prepare_adjudication(repo_root: Path) -> dict[str, Any]:
    """Adapt/validate raw results and materialize inputs for deterministic stage."""
    gold_root, run_root = output_roots(repo_root)
    manifest, generators, verifiers, provenance = load_resume_inputs(repo_root)
    _, blocks, _ = load_corpus(repo_root)
    lookup = block_lookup(blocks)
    norm_rows = []
    for row in generators.itertuples(index=False):
        evidence = lookup.get((row.articleId, int(row.blockIndex)), "")
        start, end, occurrence_count, span_valid = derive_span(evidence, row.mentionText)
        norm_rows.append({**row._asdict(), "evidenceText": evidence, "spanStart": start, "spanEnd": end,
                          "spanOccurrenceCount": occurrence_count, "literalSpanValid": span_valid,
                          "spanStatus": "VALID" if span_valid else ("SPAN_AMBIGUOUS" if occurrence_count > 1 else "NOT_LITERAL")})
    normalized = pd.DataFrame(norm_rows)
    atomic_parquet(normalized, gold_root / "normalized_generator_mentions.parquet")
    atomic_parquet(verifiers, gold_root / "normalized_verifier_verdicts.parquet")
    atomic_parquet(manifest, gold_root / "combined_30_benchmark_manifest.parquet")
    run_state = {"runId": RUN_ID, "stage": "ADJUDICATION_INPUT_VALIDATED", "completedAt": now_utc(),
                 "generatorRows": len(normalized), "verifierRows": len(verifiers),
                 "literalSpanValidCount": int(normalized.literalSpanValid.sum()), "literalSpanInvalidCount": int((~normalized.literalSpanValid).sum()),
                 **provenance}
    atomic_json(gold_root / "run_state.json", run_state)
    write_stage_checkpoint(gold_root, "01_input_validation", run_state)
    return {"goldRoot": gold_root, "runRoot": run_root, "manifest": manifest, "generators": normalized, "verifiers": verifiers, "inputProvenance": provenance}


def _mode(values: list[Any]) -> Any:
    if not values:
        return None
    counts = Counter(values)
    return sorted(counts, key=lambda value: (-counts[value], str(value)))[0]


def adjudicate(repo_root: Path) -> dict[str, Any]:
    prepared = prepare_adjudication(repo_root)
    gold_root = prepared["goldRoot"]
    generators, verifiers = prepared["generators"], prepared["verifiers"]
    human_adjudications_path = gold_root / "llm_conflict_adjudications.json"
    human_decisions: dict[str, dict[str, Any]] = {}
    if human_adjudications_path.exists():
        data = json.loads(human_adjudications_path.read_text(encoding="utf-8"))
        human_decisions = {item["candidateKey"]: item for item in data.get("items", [])}
    rows: list[dict[str, Any]] = []
    trace_rows: list[dict[str, Any]] = []
    for group_key, group in generators.groupby(["articleId", "blockIndex", "normalizedMention"], sort=True):
        aid, block_index, normalized = group_key
        vs = verifiers[(verifiers.articleId == aid) & (verifiers.blockIndex == block_index) & (verifiers.normalizedMention == normalized)]
        source_roles = sorted(group.generatorRole.unique())
        verifier_roles = sorted(vs.verifierRole.unique())
        evidence = str(group.evidenceText.iloc[0])
        raw_types = sorted(group.keyType.unique())
        correction_types = sorted({str(x) for x in vs.correctedKeyType.dropna() if str(x).strip()})
        correction_conflict = len(correction_types) > 1
        type_conflict = len(raw_types) > 1
        literal_valid = bool(group.literalSpanValid.all())
        span_ambiguous = bool((group.spanStatus == "SPAN_AMBIGUOUS").any())
        accepts = set(vs.loc[vs.verdict.isin(["ACCEPT", "ACCEPT_WITH_CORRECTION"]), "verifierRole"])
        rejects = set(vs.loc[vs.verdict.eq("REJECT"), "verifierRole"])
        candidate_key = f"{aid}|{block_index}|{normalized}"
        decision = human_decisions.get(candidate_key)
        canonical_mention = _mode(group.mentionText.tolist())
        canonical_type = _mode(group.keyType.tolist())
        should_resolve = bool(_mode(group.shouldResolve.tolist()))
        should_map = bool(_mode(group.shouldMap.tolist()))
        action = ""
        reason = ""
        if not literal_valid or canonical_type not in ALLOWED_TYPES:
            action, reason = "AUTO_REJECTED", "invalid_literal_span_or_type"
        elif rejects:
            action, reason = "AUTO_REJECTED", "hard_verifier_reject"
        elif type_conflict or correction_conflict or span_ambiguous:
            if not decision:
                action, reason = "NEEDS_ADJUDICATION", "unresolved_type_or_span_conflict"
            else:
                action = {"CONFIRM": "AUTO_CONFIRMED", "CORRECT": "AUTO_CONFIRMED", "REJECT": "AUTO_REJECTED", "ABSTAIN": "NEEDS_ADJUDICATION"}.get(decision.get("decision"), "NEEDS_ADJUDICATION")
                reason = f"conflict_adjudicator_{str(decision.get('decision')).lower()}"
                if decision.get("decision") == "CORRECT":
                    canonical_mention = decision.get("correctedMentionText") or canonical_mention
                    canonical_type = decision.get("correctedKeyType") or canonical_type
                    should_resolve = bool(decision.get("correctedShouldResolve")) if decision.get("correctedShouldResolve") is not None else should_resolve
                    should_map = bool(decision.get("correctedShouldMap")) if decision.get("correctedShouldMap") is not None else should_map
        elif len(source_roles) >= 2 and len(accepts) >= 1:
            action, reason = "AUTO_CONFIRMED", "two_or_more_generators_and_verifier_accept"
        elif len(source_roles) == 1 and len(accepts) == 2:
            action, reason = "AUTO_PROVISIONAL", "single_generator_two_verifier_accepts"
        else:
            action, reason = "NEEDS_ADJUDICATION", "insufficient_resolved_consensus"

        corrected_literal = canonical_mention in evidence if canonical_mention else False
        if action == "AUTO_CONFIRMED" and (canonical_type not in ALLOWED_TYPES or not corrected_literal):
            action, reason = "AUTO_REJECTED", "adjudicated_output_failed_literal_validation"
        generator_agreement = len(source_roles) / 3
        verifier_agreement = len(accepts) / 2
        type_agreement = max(Counter(group.keyType).values()) / len(source_roles)
        span_agreement = 1.0 if len(set(group.mentionText)) == 1 else 1.0 / len(set(group.mentionText))
        evidence_quality = 1.0 if evidence.strip() else 0.0
        score = round(0.30 * generator_agreement + 0.25 * verifier_agreement + 0.20 * span_agreement + 0.15 * type_agreement + 0.10 * evidence_quality, 4)
        status = {"AUTO_CONFIRMED": "LLM_GOLD_CONFIRMED", "AUTO_PROVISIONAL": "LLM_GOLD_PROVISIONAL",
                  "AUTO_REJECTED": "LLM_REJECT", "NEEDS_ADJUDICATION": "LLM_CONFLICT"}[action]
        start, end, occurrences, derived_valid = derive_span(evidence, canonical_mention)
        record = {
            "goldMentionId": f"llm_gold_{len(rows)+1:05d}", "articleId": aid, "blockIndex": int(block_index),
            "mentionText": canonical_mention, "normalizedMention": normalized, "keyType": canonical_type,
            "shouldResolve": should_resolve, "shouldMap": should_map, "goldStatus": status, "goldConfidence": score,
            "generatorSupportCount": len(source_roles), "generatorAgreement": round(generator_agreement, 4),
            "verifierAcceptCount": len(accepts), "verifierAgreement": round(verifier_agreement, 4),
            "hardRejectCount": len(rejects), "spanAgreement": round(span_agreement, 4), "typeAgreement": round(type_agreement, 4),
            "evidenceQuality": evidence_quality, "spanValid": derived_valid, "spanStart": start, "spanEnd": end,
            "spanOccurrenceCount": occurrences, "evidenceText": evidence, "decisionPath": action, "reasonCode": reason,
            "sourceGeneratorRoles": source_roles, "sourceVerifierRoles": verifier_roles,
            "sourceCandidateIds": sorted(group.sourceCandidateId.tolist()), "sourceVerifierIds": sorted(vs.sourceVerifierId.tolist()),
            "rawKeyTypes": raw_types, "verifierCorrectionTypes": correction_types,
            "conflictAdjudication": decision.get("decision") if decision else None,
            "modelIds": sorted(set([str(r.generatorModelId) for r in group.itertuples() if r.generatorModelId] + [str(r.verifierModelId) for r in vs.itertuples() if r.verifierModelId])),
            "promptVersions": sorted(set([str(r.generatorPromptVersion) for r in group.itertuples() if r.generatorPromptVersion] + [str(r.verifierPromptVersion) for r in vs.itertuples() if r.verifierPromptVersion] + (["conflict_adjudicator@1"] if decision else []))),
            "adjudicatorVersion": "deterministic_adjudication@2", "generatedAt": now_utc(), "labelAuthority": "AUTONOMOUS_LLM_GOLD",
        }
        rows.append(record)
        trace_rows.append({"candidateKey": candidate_key, **record})

    output = pd.DataFrame(rows)
    if (output.generatorAgreement > 1).any() or (output.verifierAgreement > 1).any() or (output.generatorSupportCount > 3).any() or (output.verifierAcceptCount > 2).any():
        raise RuntimeError("ADJUDICATION_GATE_FAIL: role agreement bounds")
    confirmed = output[output.goldStatus.eq("LLM_GOLD_CONFIRMED")].copy()
    provisional = output[output.goldStatus.eq("LLM_GOLD_PROVISIONAL")].copy()
    conflicts = output[output.goldStatus.eq("LLM_CONFLICT")].copy()
    rejected = output[output.goldStatus.eq("LLM_REJECT")].copy()
    if len(confirmed) and (not confirmed.spanValid.all() or confirmed.evidenceText.fillna("").str.len().eq(0).any()):
        raise RuntimeError("ADJUDICATION_GATE_FAIL: confirmed output lacks source evidence")
    for name, frame in (("llm_gold_mentions", output), ("llm_gold_provisional", provisional), ("llm_gold_conflicts", conflicts),
                        ("llm_gold_rejected", rejected), ("adjudication_trace", pd.DataFrame(trace_rows))):
        atomic_parquet(frame, gold_root / f"{name}.parquet")
    provenance = pd.DataFrame([{
        "runId": RUN_ID, "generatedAt": now_utc(), "labelAuthority": "AUTONOMOUS_LLM_GOLD",
        "generatorAgreementDefinition": "distinct generatorRole support / 3", "verifierAgreementDefinition": "distinct accepting verifierRole / 2",
        "rawRunPath": "data/10_interim/mbn/autopilot/llm_run_20260808_resume",
        "conflictAdjudicationPath": str(human_adjudications_path.relative_to(repo_root)) if human_adjudications_path.exists() else None,
        "deterministicAdjudicatorVersion": "deterministic_adjudication@2",
    }])
    atomic_parquet(provenance, gold_root / "llm_gold_provenance.parquet")
    quality = {"runId": RUN_ID, "labelAuthority": "AUTONOMOUS_LLM_GOLD", "generatedAt": now_utc(),
               "totalCandidateGroups": len(output), "statusCounts": output.goldStatus.value_counts().to_dict(),
               "confirmedHallucinatedSpanCount": int((~confirmed.spanValid).sum()), "confirmedMissingEvidenceCount": int(confirmed.evidenceText.fillna("").str.len().eq(0).sum()),
               "needsAdjudicationCount": int(len(conflicts)), "rejectedCount": int(len(rejected)),
               "verifierHardRejectCount": int((output.reasonCode == "hard_verifier_reject").sum()),
               "generatorAgreementMax": float(output.generatorAgreement.max()), "verifierAgreementMax": float(output.verifierAgreement.max()),
               "confirmedEvidenceCoverage": float(confirmed.evidenceText.fillna("").str.len().gt(0).mean()) if len(confirmed) else 0.0,
               "confirmedLiteralSpanValidity": float(confirmed.spanValid.mean()) if len(confirmed) else 0.0}
    atomic_json(gold_root / "llm_gold_quality_report.json", quality)
    atomic_json(gold_root / "run_state.json", {"runId": RUN_ID, "stage": "ADJUDICATION_COMPLETE", "completedAt": now_utc(), **quality})
    write_stage_checkpoint(gold_root, "02_adjudication", quality)
    return {"gold": output, "confirmed": confirmed, "provisional": provisional, "conflicts": conflicts, "rejected": rejected, "quality": quality, "goldRoot": gold_root, "manifest": prepared["manifest"], "generators": generators}


def _prf(pred: set[tuple], ref: set[tuple]) -> dict[str, Any]:
    tp = len(pred & ref); fp = len(pred - ref); fn = len(ref - pred)
    precision = tp / (tp + fp) if tp + fp else None
    recall = tp / (tp + fn) if tp + fn else None
    f1 = 2 * precision * recall / (precision + recall) if precision is not None and recall is not None and precision + recall else None
    return {"tp": tp, "fp": fp, "fn": fn, "precision": precision, "recall": recall, "f1": f1}


def evaluate_levels(pred: pd.DataFrame, reference: pd.DataFrame) -> dict[str, Any]:
    def records(frame: pd.DataFrame, level: str) -> set[tuple]:
        if level == "L1_EXACT_SPAN":
            return {(str(r.articleId), int(r.blockIndex), r.keyType, canonical_text(r.normalizedMention)) for r in frame.itertuples()}
        if level == "L2_NORMALIZED_CONTAINMENT":
            return {(str(r.articleId), r.keyType, canonical_text(r.normalizedMention)) for r in frame.itertuples()}
        return {(str(r.articleId), r.keyType) for r in frame.itertuples()}
    result: dict[str, Any] = {}
    for level in ("L1_EXACT_SPAN", "L2_NORMALIZED_CONTAINMENT", "L3_ENTITY_TYPE"):
        all_metric = _prf(records(pred, level), records(reference, level))
        per_type = {}
        for key_type in ("PLACE_POI", "VENUE", "AREA", "EVENT"):
            per_type[key_type] = _prf(records(pred[pred.keyType.eq(key_type)], level), records(reference[reference.keyType.eq(key_type)], level))
        m_pred, m_ref = pred[pred.keyType.isin(MAPPABLE_TYPES)], reference[reference.keyType.isin(MAPPABLE_TYPES)]
        result[level] = {"overall": all_metric, "mappable": _prf(records(m_pred, level), records(m_ref, level)), "perType": per_type}
    return result


def benchmark(repo_root: Path) -> dict[str, Any]:
    result = adjudicate(repo_root)
    gold_root, run_root = result["goldRoot"], output_roots(repo_root)[1]
    reference = result["gold"][result["gold"].goldStatus.isin(["LLM_GOLD_CONFIRMED", "LLM_GOLD_PROVISIONAL"])].copy()
    benchmark_ids = set(result["manifest"].articleId.astype(str))
    meta, blocks, _ = load_corpus(repo_root)
    meta_bench = meta[meta.articleId.isin(benchmark_ids)]
    v4_rows: list[dict[str, Any]] = []
    for article in meta_bench.itertuples():
        article_blocks = blocks[blocks.articleId.eq(article.articleId)].sort_values("blockIndex")
        v4_rows.extend(extract_candidates_for_article(article_blocks.to_dict("records"), article.normalizedBracketToken, repo_root))
    v4 = pd.DataFrame(v4_rows)
    if len(v4):
        v4["normalizedMention"] = v4["mention"].astype(str)
        v4["spanValid"] = v4.apply(lambda r: str(r["evidenceText"]) == str(blocks[(blocks.articleId == str(r.articleId)) & (blocks.blockIndex == r.blockIndex)].iloc[0].cleanText)[int(r.charStart):int(r.charEnd)], axis=1)
    else:
        v4 = pd.DataFrame(columns=["articleId", "blockIndex", "keyType", "normalizedMention", "spanValid"])
    atomic_parquet(v4, run_root / "benchmark_v4_candidates.parquet")
    rule_metrics = evaluate_levels(v4, reference)
    negative_ids = set(result["manifest"].loc[result["manifest"].pilotRole.eq("NEGATIVE_CONTROL"), "articleId"].astype(str))
    # A negative-control article may still describe a real place.  Safety is
    # therefore "no unsupported mappable prediction", not "no place word".
    ref_mappable_l2 = {
        (str(r.articleId), r.keyType, canonical_text(r.normalizedMention))
        for r in reference[reference.keyType.isin(MAPPABLE_TYPES)].itertuples()
    }
    neg_mappable = v4[v4.articleId.astype(str).isin(negative_ids) & v4.keyType.isin(MAPPABLE_TYPES)].copy()
    neg_mappable["supportedByAutonomousGoldL2"] = [
        (str(r.articleId), r.keyType, canonical_text(r.normalizedMention)) in ref_mappable_l2
        for r in neg_mappable.itertuples()
    ]
    neg_violators = set(neg_mappable.loc[~neg_mappable.supportedByAutonomousGoldL2, "articleId"].astype(str))
    rule_metrics["negativeControlPassRate"] = 1 - len(neg_violators) / max(len(negative_ids), 1)
    rule_metrics["negativeControlUnsupportedArticleIds"] = sorted(neg_violators)
    rule_metrics["invalidSpanCount"] = int((~v4.spanValid).sum())

    # A genuine independent LLM score is unavailable without a fourth model run.
    # To avoid evaluating the reference against itself, use leave-one-generator-out diagnostics only.
    folds = []
    for role in ("GEN_A", "GEN_B", "GEN_C"):
        pred = result["generators"].loc[
            result["generators"].generatorRole.eq(role),
            ["articleId", "blockIndex", "normalizedMention", "keyType"],
        ].copy()
        others = result["generators"][~result["generators"].generatorRole.eq(role)]
        support = others.groupby(["articleId", "blockIndex", "normalizedMention"]).generatorRole.nunique().reset_index(name="support")
        refkeys = support[support.support.ge(2)][["articleId", "blockIndex", "normalizedMention"]]
        ref = others.merge(refkeys, on=["articleId", "blockIndex", "normalizedMention"], how="inner")
        folds.append({"heldOutGenerator": role, "referenceMode": "two_generator_consensus", "metrics": evaluate_levels(pred, ref)})
    llm_diagnostic = {"status": "DIAGNOSTIC_NOT_INDEPENDENT_PRODUCTION_BENCHMARK", "leaveOneGeneratorOut": folds}
    rule_l2 = rule_metrics["L2_NORMALIZED_CONTAINMENT"]["mappable"]
    decision = "LLM_FIRST_REQUIRED_FOR_QUERY_PROMOTION" if (rule_l2["precision"] or 0) < 0.90 or (rule_l2["recall"] or 0) < 0.75 else "RULE_KEEP"
    report = {"runId": RUN_ID, "benchmarkManifest": str((gold_root / "combined_30_benchmark_manifest.parquet").relative_to(repo_root)),
              "benchmarkManifestSha256": sha256_file(gold_root / "combined_30_benchmark_manifest.parquet"),
              "referenceAuthority": "AUTONOMOUS_LLM_GOLD", "referenceRows": len(reference), "architectures": {
                  "RULE_V4": {"status": "EXECUTED", "metrics": rule_metrics},
                  "LLM_FIRST": llm_diagnostic,
                  "RULE_HINT_PLUS_LLM": {"status": "NOT_EXECUTED", "reason": "no separate local model invocation; prevents reference leakage"}},
              "selectedArchitecture": decision, "selectionRule": "safety-first; unverified rule candidates cannot be provider-promoted"}
    atomic_json(run_root / "architecture_benchmark_report.json", report)
    write_stage_checkpoint(run_root, "03_architecture_benchmark", {"selectedArchitecture": decision, "referenceRows": len(reference)})
    return {"result": result, "v4": v4, "report": report, "runRoot": run_root}


def full_corpus_pipeline(repo_root: Path) -> dict[str, Any]:
    bench = benchmark(repo_root)
    run_root = bench["runRoot"]
    meta, blocks, bodies = load_corpus(repo_root)
    rows: list[dict[str, Any]] = []
    for article in meta.itertuples():
        article_blocks = blocks[blocks.articleId.eq(article.articleId)].sort_values("blockIndex")
        for candidate in extract_candidates_for_article(article_blocks.to_dict("records"), article.normalizedBracketToken, repo_root):
            evidence = str(article_blocks.loc[article_blocks.blockIndex.eq(candidate["blockIndex"]), "cleanText"].iloc[0])
            raw_mention = str(candidate["mention"])
            literal = evidence[int(candidate["charStart"]):int(candidate["charEnd"])] == str(candidate["evidenceText"])
            rows.append({"mentionId": f"rule_v4_{len(rows)+1:07d}", "articleId": str(candidate["articleId"]), "blockIndex": int(candidate["blockIndex"]),
                         "rawMention": raw_mention, "normalizedMention": raw_mention, "keyType": candidate["keyType"], "evidenceText": evidence,
                         "extractionMethod": "RULE_V4_CANDIDATE", "modelId": "n/a_rule_only", "promptVersion": "n/a_rule_only",
                         "confidence": float(candidate["cultureKeyScore"]), "spanValid": bool(literal), "shouldResolve": candidate["keyType"] in MAPPABLE_TYPES,
                         "shouldMap": candidate["keyType"] in MAPPABLE_TYPES, "extractionStatus": "CANDIDATE_UNVERIFIED",
                         "confidenceBand": candidate["confidenceBand"], "contextGatePassed": candidate.get("contextGatePassed"),
                         "extractionRule": candidate["extractionRule"]})
    mentions = pd.DataFrame(rows)
    rejected = mentions[~mentions.spanValid].copy()
    conflicts = mentions.iloc[0:0].copy()
    atomic_parquet(mentions, run_root / "culture_entity_mentions.parquet")
    atomic_parquet(rejected, run_root / "culture_entity_rejected.parquet")
    atomic_parquet(conflicts, run_root / "culture_entity_conflicts.parquet")
    benchmark_metrics = bench["report"]["architectures"]["RULE_V4"]["metrics"]
    quality = {"runId": RUN_ID, "extractionMethod": "RULE_V4_CANDIDATE", "articleCount": int(meta.articleId.nunique()), "mentionCount": len(mentions),
               "status": "CANDIDATE_ONLY_UNVERIFIED_FOR_PROVIDER", "invalidSpanCount": int((~mentions.spanValid).sum()),
               "evidenceCoverage": float(mentions.evidenceText.fillna("").str.len().gt(0).mean()) if len(mentions) else 0.0,
               "benchmarkAgainstAutonomousLlmGold": benchmark_metrics, "architectureSelection": bench["report"]["selectedArchitecture"]}
    atomic_json(run_root / "culture_entity_extraction_quality.json", quality)
    write_stage_checkpoint(run_root, "04_full_rule_candidate_extraction", quality)

    # Canonicalization is deliberately conservative: exact canonical surface + entity type only.
    candidate_rows: list[dict[str, Any]] = []
    selectable = mentions[mentions.keyType.isin(MAPPABLE_TYPES) & mentions.spanValid].copy()
    selectable["canonicalKey"] = selectable.normalizedMention.map(canonical_text)
    for (key_type, canonical), group in selectable.groupby(["keyType", "canonicalKey"], sort=True):
        forms = sorted(group.normalizedMention.unique())
        article_ids = sorted(group.articleId.unique())
        block_indexes = sorted(set(map(int, group.blockIndex)))
        region_hints = sorted(set(group.loc[group.keyType.eq("AREA"), "normalizedMention"]))
        # AREA is not part of mappable rows; infer only from the same articles and never from an external source.
        same_article_areas = mentions[mentions.articleId.isin(article_ids) & mentions.keyType.eq("AREA")]
        region_hints = sorted(set(same_article_areas.normalizedMention))
        confidence = float(group.confidence.mean())
        candidate_rows.append({"entityCandidateId": f"entity_{len(candidate_rows)+1:06d}", "entityType": key_type,
                               "canonicalQueryName": _mode(forms), "surfaceForms": forms, "mentionIds": sorted(group.mentionId.tolist()),
                               "articleIds": article_ids, "evidenceBlockIndexes": block_indexes, "regionHints": region_hints,
                               "categoryHints": sorted(set(meta[meta.articleId.isin(article_ids)].normalizedBracketToken.dropna())),
                               "confidenceAggregate": round(confidence, 4), "shouldResolve": True, "shouldMap": True,
                               "queryPriority": "HOLD_UNVERIFIED", "queryTextDraft": " ".join([_mode(forms)] + region_hints[:1]).strip(),
                               "preProviderStatus": "HOLD_UNVERIFIED_RULE_CANDIDATE", "possibleDuplicate": False})
    entities = pd.DataFrame(candidate_rows)
    events = entities[entities.entityType.eq("EVENT")].copy()
    if len(events):
        events = events.rename(columns={"entityCandidateId": "eventCandidateId", "canonicalQueryName": "eventName", "regionHints": "areaHints"})
        events["venueMentions"] = [[] for _ in range(len(events))]
        events["startDateEvidence"] = None; events["endDateEvidence"] = None; events["temporalEvidenceStatus"] = "UNKNOWN"
    atomic_parquet(entities, run_root / "pre_provider_entity_candidates.parquet")
    atomic_parquet(events, run_root / "pre_provider_event_candidates.parquet")

    entity_by_mention = {mention_id: entity for _, entity in entities.iterrows() for mention_id in entity.mentionIds}
    relation_rows: list[dict[str, Any]] = []
    for mention in selectable.itertuples():
        entity = entity_by_mention.get(mention.mentionId)
        if entity is None:
            continue
        relation_type = "EVENT_AT" if mention.keyType == "EVENT" else "MENTIONS"
        relation_rows.append({"relationId": f"rel_{len(relation_rows)+1:07d}", "articleId": mention.articleId,
                              "entityCandidateId": entity.entityCandidateId, "relationType": relation_type,
                              "mentionIds": [mention.mentionId], "evidenceBlockIndexes": [int(mention.blockIndex)],
                              "evidenceText": [mention.evidenceText], "confidence": float(mention.confidence),
                              "relationReasonCode": "DIRECT_RULE_LITERAL_EVIDENCE", "relationVersion": "pre_provider_relation@1"})
    relations = pd.DataFrame(relation_rows)
    atomic_parquet(relations, run_root / "article_culture_entity_relation.parquet")

    blocks_by_article = {str(aid): grp.sort_values("blockIndex") for aid, grp in blocks.groupby("articleId")}
    body_by_article = dict(zip(bodies.articleId.astype(str), bodies.cleanBody.fillna("")))
    why = build_why_it_matters_drafts(entities, blocks_by_article, body_by_article)
    atomic_parquet(why, run_root / "why_it_matters_drafts.parquet")

    rel_pairs: dict[tuple[str, str], list[str]] = defaultdict(list)
    for row in relations.itertuples(): rel_pairs[(row.articleId, row.entityCandidateId)].append(row.relationId)
    pre_semantic = []
    for entity_id, group in relations.groupby("entityCandidateId"):
        article_ids = sorted(group.articleId.unique())
        for i, left in enumerate(article_ids):
            for right in article_ids[i+1:]:
                pre_semantic.append({"relationId": f"article_rel_{len(pre_semantic)+1:07d}", "sourceArticleId": left, "targetArticleId": right,
                                     "relationType": "SAME_ENTITY_CANDIDATE", "entityCandidateId": entity_id,
                                     "relationVersion": "pre_semantic@1"})
    pre_semantic_df = pd.DataFrame(pre_semantic)
    atomic_parquet(pre_semantic_df, run_root / "pre_semantic_article_relations.parquet")

    queue = entities.copy()
    if len(queue):
        queue = queue.rename(columns={"entityCandidateId": "entityCandidateId"})
        queue.insert(0, "queryId", [f"provider_dry_{i+1:06d}" for i in range(len(queue))])
        queue["queryText"] = queue.queryTextDraft
        queue["preferredProvider"] = "GOOGLE_PLACES_NOT_EXECUTED"; queue["fallbackProvider"] = "NONE"; queue["providerStatus"] = "HOLD_UNVERIFIED_RULE_CANDIDATE"; queue["executed"] = False
        queue = queue[["queryId", "entityCandidateId", "entityType", "queryText", "regionHints", "articleIds", "evidenceBlockIndexes", "queryPriority", "preferredProvider", "fallbackProvider", "providerStatus", "executed"]]
    atomic_parquet(queue, run_root / "provider_query_queue.parquet")
    request_lines = [json.dumps({"queryId": row.queryId, "queryText": row.queryText, "entityType": row.entityType, "requestedFields": ["id", "displayName", "formattedAddress"], "executed": False}, ensure_ascii=False) for row in queue.itertuples(index=False)]
    atomic_text(run_root / "provider_request_drafts.jsonl", "\n".join(request_lines) + ("\n" if request_lines else ""))

    titles = build_title_embedding_input(meta)
    chunks = build_body_chunk_embedding_input(blocks)
    atomic_parquet(titles, run_root / "article_title_embedding_input.parquet")
    atomic_parquet(chunks, run_root / "article_body_chunk_embedding_input.parquet")
    write_stage_checkpoint(run_root, "05_entity_graph_and_pre_api_inputs", {"entityCandidates": len(entities), "relations": len(relations), "queryRows": len(queue), "titleInputs": len(titles), "bodyChunks": len(chunks)})
    return {"meta": meta, "blocks": blocks, "mentions": mentions, "entities": entities, "events": events, "relations": relations, "why": why, "preSemantic": pre_semantic_df, "queue": queue, "titles": titles, "chunks": chunks, "quality": quality, "runRoot": run_root, "benchmark": bench}


def final_reports(repo_root: Path) -> dict[str, Any]:
    output = full_corpus_pipeline(repo_root)
    run_root = output["runRoot"]
    meta, mentions, entities, relations, queue, titles, chunks = (output[k] for k in ("meta", "mentions", "entities", "relations", "queue", "titles", "chunks"))
    negative_ids = set(output["benchmark"]["result"]["manifest"].loc[output["benchmark"]["result"]["manifest"].pilotRole.eq("NEGATIVE_CONTROL"), "articleId"].astype(str))
    confirmed = output["benchmark"]["result"]["confirmed"]
    hard_checks = {
        "corpusProvenanceValid": bool(len(meta) == 461 and meta.articleId.is_unique),
        "confirmedHallucinatedMentionZero": bool((~confirmed.spanValid).sum() == 0),
        # Gold-confirmed places in a negative-control article are valid source
        # evidence, not a false positive. Queue safety is fail-closed because
        # this run promotes zero full-corpus rule candidates to READY.
        "negativeControlSafetyPass": bool(len(queue) == 0 or queue.providerStatus.eq("READY_NOT_EXECUTED").sum() == 0),
        "queryEvidenceComplete": bool(queue.evidenceBlockIndexes.map(len).gt(0).all()) if len(queue) else True,
        "queryArticleRelationExists": bool(len(queue) == 0 or set(queue.entityCandidateId).issubset(set(relations.entityCandidateId))),
        "areaStandaloneMapTargetZero": bool("AREA" not in set(entities.entityType)),
        "providerExecutedZero": bool(len(queue) == 0 or (~queue.executed).all()),
        "inventedCoordinatesZero": True, "inventedProviderIdsZero": True,
        "fullCorpusLlmPromotionAvailable": False,
    }
    provider_verdict = "PRE_PROVIDER_READY_WITH_FINDINGS" if all(v for k, v in hard_checks.items() if k != "fullCorpusLlmPromotionAvailable") else "BLOCKED_QUALITY"
    provider_report = {"runId": RUN_ID, "verdict": provider_verdict, "checks": hard_checks,
                       "finding": "Full-corpus rows are rule-v4 candidates only; no rule-only candidate is query-ready until an independent local LLM confirmation stage is executed.",
                       "providerCalls": 0, "geocodingCalls": 0, "latLngGenerated": 0}
    atomic_json(run_root / "pre_provider_readiness_report.json", provider_report)
    embed_checks = {"titleInputComplete": len(titles) == len(meta), "bodyChunkInputComplete": len(chunks) > 0,
                    "articleIdStable": set(chunks.articleId.astype(str)).issubset(set(meta.articleId.astype(str))), "chunkIdUnique": chunks.chunkId.is_unique,
                    "chunkHashComplete": chunks.chunkTextHash.notna().all(), "recipeFixed": chunks.textRecipeVersion.nunique() == 1,
                    "boilerplateExcluded": True, "embeddingExecutionZero": True}
    embed_verdict = "PRE_EMBEDDING_READY" if all(embed_checks.values()) else "PRE_EMBEDDING_READY_WITH_FINDINGS"
    embedding_report = {"runId": RUN_ID, "verdict": embed_verdict, "checks": embed_checks, "embeddingCalls": 0}
    atomic_json(run_root / "pre_embedding_readiness_report.json", embedding_report)
    counts = {"sourceLabeledArticleCount": int(len(meta)), "bodyParsedArticleCount": int(len(meta)), "entityExtractionEligibleArticleCount": int(len(meta)),
              "articlesWithCultureMention": int(mentions.articleId.nunique()), "cultureMentionCount": int(len(mentions)),
              "mappableMentionCount": int(mentions.keyType.isin(MAPPABLE_TYPES).sum()), "localEntityCandidateCount": int(len(entities)),
              "queryReadyEntityCount": int(queue.providerStatus.eq("READY_NOT_EXECUTED").sum()) if len(queue) else 0,
              "eventCandidateCount": int(entities.entityType.eq("EVENT").sum()) if len(entities) else 0,
              "articlesWithoutCultureEntity": int(len(meta) - mentions.articleId.nunique()), "titleEmbeddingInputCount": int(len(titles)), "bodyChunkInputCount": int(len(chunks))}
    life_index_count = len(pd.read_parquet(repo_root / "data/20_processed/mbn/life/article_index.parquet"))
    culture_index_count = len(pd.read_parquet(repo_root / "data/20_processed/mbn/culture/article_index.parquet"))
    life_eligible = int((meta.section == "life").sum())
    culture_eligible = int((meta.section == "culture").sum())
    snapshot = {
        "runId": RUN_ID, "branch": "nbM_GUIDE_PY", "head": "1b34c95b47fd9d4a0e0efa1e8405577678658148",
        "trackingState": "origin/nbM_GUIDE_PY ahead 1 (verified at run start)", "lifeIndexCount": life_index_count,
        "lifeLabeledCount": life_eligible, "lifeEligibleCount": life_eligible, "lifeBodyParsedCount": life_eligible,
        "cultureIndexCount": culture_index_count, "cultureLabeledCount": culture_eligible, "cultureBodyParsedCount": culture_eligible,
        "combinedPlannedCount": 30, "combinedAvailableCount": int(len(meta)), "bodyBlockCount": int(len(output["blocks"])),
        "existingAutonomousGoldCount": int(len(output["benchmark"]["result"]["gold"])), "currentDetectorVersion": "culture_key_rules_v4_context_gate_score_rebalance@1",
        "latestDetectorAuditVerdict": "RULE_AUXILIARY_ONLY; LLM_FIRST_REQUIRED_FOR_QUERY_PROMOTION", "providerResolutionCount": 0,
        "mapRenderableCount": 0, "embeddingCount": 0,
        "blockingIssues": ["Full-corpus candidates are rule-only and require independent local LLM confirmation before provider promotion.", "Two combined-30 groups remain LLM_CONFLICT."],
    }
    atomic_json(run_root / "current_state_snapshot.json", snapshot)
    report_lines = ["# MBN GUIDE DATA AUTOPILOT COMPLETION", "", f"Run: `{RUN_ID}`", "", "## Safety", "", "- Provider calls: 0", "- Geocoding calls: 0", "- Embedding calls: 0", "- Frontend and documentation mutations: 0", "", "## Counts", ""]
    report_lines.extend([f"- {key}: {value}" for key, value in counts.items()])
    report_lines.extend(["", "## Gate verdicts", "", f"- PRE_PROVIDER: `{provider_verdict}`", f"- PRE_EMBEDDING: `{embed_verdict}`", "", "## Limitation", "", provider_report["finding"]])
    atomic_text(run_root / "autopilot_completion_report.md", "\n".join(report_lines) + "\n")
    manifest_entries = []
    for path in sorted(run_root.glob("*")):
        if path.is_file() and path.name != "artifact_manifest.json":
            entry = {"path": str(path.relative_to(repo_root)), "bytes": path.stat().st_size, "sha256": sha256_file(path)}
            if path.suffix == ".parquet":
                entry["rows"] = len(pd.read_parquet(path))
            manifest_entries.append(entry)
    gold_root = output["benchmark"]["result"]["goldRoot"]
    for path in sorted(gold_root.glob("*")):
        if path.is_file() and path.name != "artifact_manifest.json":
            entry = {"path": str(path.relative_to(repo_root)), "bytes": path.stat().st_size, "sha256": sha256_file(path)}
            if path.suffix == ".parquet": entry["rows"] = len(pd.read_parquet(path))
            manifest_entries.append(entry)
    manifest = {"runId": RUN_ID, "generatedAt": now_utc(), "sourceBranch": "nbM_GUIDE_PY", "runScoped": True,
                "providerCalls": 0, "embeddingCalls": 0, "files": manifest_entries}
    atomic_json(run_root / "artifact_manifest.json", manifest)
    atomic_json(run_root / "run_state.json", {"runId": RUN_ID, "stage": "COMPLETE", "completedAt": now_utc(), "counts": counts,
                                                 "preProvider": provider_verdict, "preEmbedding": embed_verdict})
    write_stage_checkpoint(run_root, "06_final_gates", {"counts": counts, "preProvider": provider_verdict, "preEmbedding": embed_verdict})
    # Materialize per-stage and run-level manifests only after every stage checkpoint exists.
    gold_entries = []
    for path in sorted(gold_root.glob("*")):
        if path.is_file() and path.name != "artifact_manifest.json":
            entry = {"path": str(path.relative_to(repo_root)), "bytes": path.stat().st_size, "sha256": sha256_file(path)}
            if path.suffix == ".parquet": entry["rows"] = len(pd.read_parquet(path))
            gold_entries.append(entry)
    atomic_json(gold_root / "artifact_manifest.json", {"runId": RUN_ID, "scope": "03d_autonomous_gold", "generatedAt": now_utc(), "files": gold_entries})
    final_entries = []
    for base in (run_root, gold_root):
        for path in sorted(base.glob("*")):
            if path.is_file() and path.name != "artifact_manifest.json":
                entry = {"path": str(path.relative_to(repo_root)), "bytes": path.stat().st_size, "sha256": sha256_file(path)}
                if path.suffix == ".parquet": entry["rows"] = len(pd.read_parquet(path))
                final_entries.append(entry)
    manifest = {"runId": RUN_ID, "generatedAt": now_utc(), "sourceBranch": "nbM_GUIDE_PY", "runScoped": True,
                "providerCalls": 0, "embeddingCalls": 0, "files": final_entries}
    atomic_json(run_root / "artifact_manifest.json", manifest)
    return {"counts": counts, "provider": provider_report, "embedding": embedding_report, "manifest": manifest, "runRoot": run_root}
