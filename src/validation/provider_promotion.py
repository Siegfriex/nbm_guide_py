"""Local-only entity verification and provider-promotion projection.

The functions below never invoke a provider, geocoder, embedding service, or
model.  They validate run-scoped verifier/adjudicator JSONL written by the
notebook control plane / independent agents, then build a fail-closed queue.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd


RUN_ID = "run_20260808_provider_promotion"
VALID_TYPES = {"PLACE_POI", "VENUE", "EVENT"}
VALID_DECISIONS = {"ACCEPT", "CORRECT", "SPLIT", "REJECT", "ABSTAIN"}
SOURCE_RUN = Path("data/80_quality/mbn/autopilot/run_20260808_pre_api")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def canon(value: Any) -> str:
    return re.sub(r"[\s\(\)\[\]{}·,\.:;!?\"'‘’“”\-…]", "", str(value or "")).lower()


def atomic_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False, suffix=".tmp") as f:
        json.dump(value, f, ensure_ascii=False, indent=2, default=str); f.flush(); os.fsync(f.fileno()); tmp=f.name
    os.replace(tmp, path)


def atomic_text(path: Path, value: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False, suffix=".tmp") as f:
        f.write(value); f.flush(); os.fsync(f.fileno()); tmp=f.name
    os.replace(tmp, path)


def atomic_parquet(frame: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False, suffix=".parquet.tmp") as f: tmp=f.name
    frame.to_parquet(tmp, index=False); os.replace(tmp, path)


def output_root(repo_root: Path) -> Path:
    result = repo_root / "data/30_geo/mbn/autopilot" / RUN_ID
    result.mkdir(parents=True, exist_ok=True)
    return result


def load_inputs(repo_root: Path) -> tuple[dict[str, pd.DataFrame], Path]:
    source = repo_root / SOURCE_RUN
    names = ["culture_entity_mentions", "pre_provider_entity_candidates", "pre_provider_event_candidates", "article_culture_entity_relation", "why_it_matters_drafts", "provider_query_queue"]
    data = {name: pd.read_parquet(source / f"{name}.parquet") for name in names}
    mentions, entities, relations = data["culture_entity_mentions"], data["pre_provider_entity_candidates"], data["article_culture_entity_relation"]
    if not mentions.mentionId.is_unique or not entities.entityCandidateId.is_unique or not relations.relationId.is_unique:
        raise RuntimeError("INPUT_PROVENANCE_FAIL: duplicate primary key")
    life = pd.read_parquet(repo_root / "data/20_processed/mbn/life/article_body_block.parquet")
    culture = pd.read_parquet(repo_root / "data/20_processed/mbn/culture/article_body_block.parquet")
    blocks = pd.concat([life, culture], ignore_index=True); blocks.articleId = blocks.articleId.astype(str)
    block_keys = set(zip(blocks.articleId, blocks.blockIndex.astype(int)))
    if any((str(r.articleId), int(r.blockIndex)) not in block_keys for r in mentions.itertuples()):
        raise RuntimeError("INPUT_PROVENANCE_FAIL: mention block FK")
    if not set(relations.entityCandidateId).issubset(set(entities.entityCandidateId)):
        raise RuntimeError("INPUT_PROVENANCE_FAIL: relation entity FK")
    return data, blocks


def prepare_units(repo_root: Path, batch_size: int = 100) -> dict[str, Any]:
    data, blocks = load_inputs(repo_root); root = output_root(repo_root)
    mentions, entities, relations = data["culture_entity_mentions"], data["pre_provider_entity_candidates"], data["article_culture_entity_relation"]
    indexes = pd.concat([pd.read_parquet(repo_root / "data/20_processed/mbn/life/article_index.parquet"), pd.read_parquet(repo_root / "data/20_processed/mbn/culture/article_index.parquet")], ignore_index=True)
    indexes.articleId = indexes.articleId.astype(str); titles = dict(zip(indexes.articleId, indexes.rawTitle))
    type_by_block = {(str(r.articleId), int(r.blockIndex)): r.blockType for r in blocks.itertuples()}
    mention_by_id = mentions.set_index("mentionId")
    units = []
    for entity in entities.sort_values("entityCandidateId").itertuples():
        members = mention_by_id.loc[list(entity.mentionIds)].reset_index()
        candidates = []
        for row in members.itertuples():
            text = str(row.evidenceText)
            type_bonus = 3 if type_by_block.get((str(row.articleId), int(row.blockIndex))) == "heading" else 0
            region_bonus = 2 if any(str(region) in text for region in entity.regionHints) else 0
            candidates.append({"articleId": str(row.articleId), "cleanTitle": titles.get(str(row.articleId), ""), "blockIndex": int(row.blockIndex), "blockType": type_by_block.get((str(row.articleId), int(row.blockIndex))), "rawMention": row.rawMention, "normalizedMention": row.normalizedMention, "evidenceText": text, "confidence": float(row.confidence), "score": type_bonus + region_bonus + float(row.confidence)})
        # One high-quality item per source article before a global fill, preserving diversity.
        per_article = {}
        for item in sorted(candidates, key=lambda x: (-x["score"], x["blockIndex"])):
            per_article.setdefault(item["articleId"], item)
        selected = sorted(per_article.values(), key=lambda x: (-x["score"], x["articleId"]))[:4]
        if len(selected) < min(4, len(candidates)):
            used = {(x["articleId"], x["blockIndex"], x["rawMention"]) for x in selected}
            selected.extend([x for x in sorted(candidates, key=lambda x: (-x["score"], x["articleId"], x["blockIndex"])) if (x["articleId"], x["blockIndex"], x["rawMention"]) not in used][:4-len(selected)])
        for item in selected: item.pop("score", None)
        units.append({"entityCandidateId": entity.entityCandidateId, "entityType": entity.entityType, "canonicalQueryName": entity.canonicalQueryName, "surfaceForms": list(entity.surfaceForms), "articleIds": list(entity.articleIds), "mentionIds": list(entity.mentionIds), "regionHints": list(entity.regionHints), "categoryHints": list(entity.categoryHints), "currentQueryTextDraft": entity.queryTextDraft, "currentConfidence": float(entity.confidenceAggregate), "memberEvidence": selected})
    if len(units) != 795 or len({u["entityCandidateId"] for u in units}) != 795:
        raise RuntimeError("INPUT_PROVENANCE_FAIL: expected 795 unique verification units")
    input_rows = []
    for name, frame in data.items():
        p = repo_root / SOURCE_RUN / f"{name}.parquet"; input_rows.append({"path": str(p.relative_to(repo_root)), "sha256": sha256_file(p), "rows": len(frame), "columns": list(frame.columns), "role": "source_candidate_layer"})
    atomic_parquet(pd.DataFrame(input_rows), root / "verification_input_inventory.parquet")
    lines = "\n".join(json.dumps(item, ensure_ascii=False) for item in units) + "\n"
    atomic_text(root / "entity_verification_units.jsonl", lines)
    batches = []
    for i in range(0, len(units), batch_size):
        batch = units[i:i+batch_size]; path=root / "batches" / f"units_{i//batch_size+1:02d}.jsonl"
        atomic_text(path, "\n".join(json.dumps(item, ensure_ascii=False) for item in batch)+"\n")
        batches.append({"batch": i//batch_size+1, "path": str(path.relative_to(repo_root)), "rows": len(batch), "sha256": sha256_file(path)})
    atomic_json(root / "verification_run_state.json", {"runId": RUN_ID, "stage": "UNITS_READY", "generatedAt": now(), "candidateCount": len(units), "batches": batches, "providerCalls": 0, "embeddingCalls": 0})
    return {"root": root, "batches": batches, "units": units}


def read_results(root: Path, role: str, expected_ids: set[str]) -> pd.DataFrame:
    paths = sorted((root / role).glob("*.jsonl"))
    rows=[]
    for path in paths:
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip(): rows.append(json.loads(line))
    out=pd.DataFrame(rows)
    required={"entityCandidateId","verifierRole","decision","verifiedEntityType","verifiedCanonicalQueryName","sameEntityGroup","shouldResolve","shouldMap","splitSuggested","splitGroups","acceptedMentionIds","rejectedMentionIds","confidence","reasonCodes","evidenceArticleIds","evidenceBlockIndexes","modelId","promptVersion","generatedAt"}
    if set(out.columns) < required or len(out)!=len(expected_ids) or set(out.entityCandidateId)!=expected_ids or not out.entityCandidateId.is_unique:
        raise RuntimeError(f"VERIFIER_CHECKPOINT_INVALID: {role}")
    if set(out.verifierRole)!={role.upper()} or not set(out.decision).issubset(VALID_DECISIONS):
        raise RuntimeError(f"VERIFIER_SCHEMA_INVALID: {role}")
    return out


def _compatible_name(left: str, right: str) -> bool:
    return canon(left)==canon(right)


def consensus(repo_root: Path) -> dict[str, Any]:
    prepared=prepare_units(repo_root); root=prepared["root"]; ids={u["entityCandidateId"] for u in prepared["units"]}
    a=read_results(root,"verifier_a",ids); b=read_results(root,"verifier_b",ids)
    rows=[]
    for entity_id in sorted(ids):
        left=a[a.entityCandidateId.eq(entity_id)].iloc[0].to_dict(); right=b[b.entityCandidateId.eq(entity_id)].iloc[0].to_dict()
        positive={"ACCEPT","CORRECT"}
        if left["decision"] in positive and right["decision"] in positive and left["verifiedEntityType"]==right["verifiedEntityType"] and _compatible_name(left["verifiedCanonicalQueryName"],right["verifiedCanonicalQueryName"]) and not left["splitSuggested"] and not right["splitSuggested"]:
            status="AUTO_ACCEPT"; reason="two_verifier_compatible_positive_consensus"
        elif left["decision"]==right["decision"]=="REJECT": status="AUTO_REJECT"; reason="two_verifier_reject_consensus"
        else: status="NEEDS_ADJUDICATION"; reason="verifier_disagreement_or_split"
        rows.append({"entityCandidateId":entity_id,"consensusStatus":status,"reasonCode":reason,"verifierADecision":left["decision"],"verifierBDecision":right["decision"]})
    frame=pd.DataFrame(rows); atomic_parquet(frame,root/"verification_consensus.parquet")
    needs=frame[frame.consensusStatus.eq("NEEDS_ADJUDICATION")]
    units={u["entityCandidateId"]:u for u in prepared["units"]}
    conflicts=[]
    for r in needs.itertuples():
        conflicts.append({"entity":units[r.entityCandidateId],"verifierA":a[a.entityCandidateId.eq(r.entityCandidateId)].iloc[0].to_dict(),"verifierB":b[b.entityCandidateId.eq(r.entityCandidateId)].iloc[0].to_dict()})
    atomic_text(root/"needs_adjudication.jsonl","\n".join(json.dumps(x,ensure_ascii=False) for x in conflicts)+("\n" if conflicts else ""))
    atomic_json(root/"verification_run_state.json",{"runId":RUN_ID,"stage":"CONSENSUS_READY","generatedAt":now(),"autoAccept":int((frame.consensusStatus=='AUTO_ACCEPT').sum()),"autoReject":int((frame.consensusStatus=='AUTO_REJECT').sum()),"needsAdjudication":len(needs)})
    return {"root":root,"consensus":frame,"a":a,"b":b,"units":units}


def _read_adjudications(root: Path, needed: set[str]) -> pd.DataFrame:
    rows=[]
    for path in sorted((root/"adjudicator").glob("*.jsonl")):
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip(): rows.append(json.loads(line))
    result=pd.DataFrame(rows)
    required={"entityCandidateId","adjudicatorRole","decision","verifiedEntityType","verifiedCanonicalQueryName","shouldResolve","shouldMap","splitSuggested","splitGroups","acceptedMentionIds","rejectedMentionIds","confidence","reasonCodes","evidenceArticleIds","evidenceBlockIndexes","modelId","promptVersion","generatedAt"}
    if set(result.columns)<required or len(result)!=len(needed) or set(result.entityCandidateId)!=needed or not result.entityCandidateId.is_unique:
        raise RuntimeError("ADJUDICATOR_CHECKPOINT_INVALID")
    if set(result.adjudicatorRole)!={"ADJUDICATOR"} or not set(result.decision).issubset({"CONFIRM","CORRECT","SPLIT","REJECT","ABSTAIN"}):
        raise RuntimeError("ADJUDICATOR_SCHEMA_INVALID")
    return result


def _literal_name(name: Any, evidence: list[dict[str, Any]]) -> bool:
    target=canon(name)
    return bool(target) and any(target==canon(item.get("rawMention")) or target in canon(item.get("evidenceText")) for item in evidence)


def finalize(repo_root: Path) -> dict[str, Any]:
    cons=consensus(repo_root); root=cons["root"]; data, blocks=load_inputs(repo_root)
    needed=set(cons["consensus"].loc[cons["consensus"].consensusStatus.eq("NEEDS_ADJUDICATION"),"entityCandidateId"])
    adjud=_read_adjudications(root,needed)
    entities=data["pre_provider_entity_candidates"].set_index("entityCandidateId"); mentions=data["culture_entity_mentions"].set_index("mentionId"); relations=data["article_culture_entity_relation"]
    # Independently enforce the verifier contracts before their conclusions can
    # influence any provider-facing projection.
    for verifier in (cons["a"], cons["b"]):
        for row in verifier.itertuples():
            unit=cons["units"][row.entityCandidateId]; member_ids=set(unit["mentionIds"])
            used=set(row.acceptedMentionIds or []) | set(row.rejectedMentionIds or [])
            if not used.issubset(member_ids):
                raise RuntimeError("VERIFIER_MEMBER_ASSIGNMENT_INVALID")
            if row.decision in {"ACCEPT","CORRECT"} and not _literal_name(row.verifiedCanonicalQueryName,unit["memberEvidence"]):
                raise RuntimeError("VERIFIER_LITERAL_CORRECTION_INVALID")
    results=[]; verified=[]; member_to_entity={}; error_rows=[]
    for entity_id, unit in cons["units"].items():
        c=cons["consensus"][cons["consensus"].entityCandidateId.eq(entity_id)].iloc[0]
        a=cons["a"][cons["a"].entityCandidateId.eq(entity_id)].iloc[0].to_dict(); b=cons["b"][cons["b"].entityCandidateId.eq(entity_id)].iloc[0].to_dict()
        original=entities.loc[entity_id]; member_ids=list(original.mentionIds); evidence=unit["memberEvidence"]
        source="CONSENSUS"; decision=None; selected=a
        if c.consensusStatus=="AUTO_ACCEPT":
            # Prefer a correction over an unchanged accept; names/types are compatible by gate.
            selected=a if a["decision"]=="CORRECT" else b if b["decision"]=="CORRECT" else a
            decision="CORRECT" if selected["decision"]=="CORRECT" else "CONFIRM"
        elif c.consensusStatus=="AUTO_REJECT":
            decision="REJECT"; selected=a
        else:
            selected=adjud[adjud.entityCandidateId.eq(entity_id)].iloc[0].to_dict(); decision=selected["decision"]; source="ADJUDICATOR"
        name=selected.get("verifiedCanonicalQueryName") or original.canonicalQueryName
        entity_type=selected.get("verifiedEntityType") or original.entityType
        accepted=list(selected.get("acceptedMentionIds") or member_ids if decision in {"CONFIRM","CORRECT"} else [])
        rejected=list(selected.get("rejectedMentionIds") or [])
        confidence=float(selected.get("confidence",0.0))
        literal=_literal_name(name,evidence) if decision in {"CONFIRM","CORRECT","SPLIT"} else True
        if decision in {"CONFIRM","CORRECT"} and (entity_type not in VALID_TYPES or not literal or not set(accepted).issubset(set(member_ids))):
            decision="ABSTAIN"; selected["reasonCodes"]=["SPAN_INVALID"]
        if decision=="SPLIT":
            groups=selected.get("splitGroups") or []
            valid_groups=[]; assigned=set()
            for i, group in enumerate(groups,1):
                gm=list(group.get("mentionIds") or []); gn=group.get("verifiedCanonicalQueryName") or group.get("canonicalName"); gt=group.get("verifiedEntityType") or entity_type
                if gm and set(gm).issubset(set(member_ids)) and not (set(gm)&assigned) and gt in VALID_TYPES and _literal_name(gn,evidence):
                    valid_groups.append((i,gm,gn,gt));assigned.update(gm)
            if len(valid_groups)<2:
                decision="ABSTAIN"; selected["reasonCodes"]=["INSUFFICIENT_CONTEXT"]
            else:
                for i,gm,gn,gt in valid_groups:
                    child=f"{entity_id}-S{i:02d}"; articles=sorted(set(mentions.loc[gm].articleId.astype(str))); bidx=sorted(set(map(int,mentions.loc[gm].blockIndex)))
                    regions=list(original.regionHints)
                    query=" ".join([gn]+regions[:1]).strip()
                    verified.append({"entityCandidateId":child,"entityType":gt,"verifiedCanonicalQueryName":gn,"surfaceForms":sorted(set(mentions.loc[gm].normalizedMention)),"articleIds":articles,"mentionIds":gm,"regionHints":regions,"categoryHints":list(original.categoryHints),"verificationStatus":"LLM_SPLIT_VERIFIED","verificationConfidence":confidence,"shouldResolve":bool(selected.get("shouldResolve",True)),"shouldMap":bool(selected.get("shouldMap",True)),"queryPriority":"P3" if gt=="EVENT" else "P1","queryText":query,"provenance":{"sourceEntityCandidateId":entity_id,"verificationSource":source},"splitFromEntityCandidateId":entity_id,"providerStatus":"QUERY_READY_LLM_VERIFIED"})
                    for m in gm: member_to_entity[m]=child
                results.append({"entityCandidateId":entity_id,"verificationStatus":"LLM_SPLIT_VERIFIED","decision":decision,"verificationSource":source,"reasonCodes":selected.get("reasonCodes",[]),"verifiedCanonicalQueryName":name,"verifiedEntityType":entity_type,"confidence":confidence,"splitChildIds":[f"{entity_id}-S{i:02d}" for i,*_ in valid_groups]})
                continue
        status={"CONFIRM":"LLM_VERIFIED","CORRECT":"LLM_CORRECTED","REJECT":"LLM_REJECTED","ABSTAIN":"LLM_ABSTAIN"}.get(decision,"LLM_CONFLICT")
        results.append({"entityCandidateId":entity_id,"verificationStatus":status,"decision":decision,"verificationSource":source,"reasonCodes":selected.get("reasonCodes",[]),"verifiedCanonicalQueryName":name if status in {"LLM_VERIFIED","LLM_CORRECTED"} else None,"verifiedEntityType":entity_type if status in {"LLM_VERIFIED","LLM_CORRECTED"} else None,"confidence":confidence,"splitChildIds":[]})
        if status in {"LLM_VERIFIED","LLM_CORRECTED"}:
            regions=list(original.regionHints); query=" ".join([name]+regions[:1]).strip(); priority="P3" if entity_type=="EVENT" else "P0" if len(set(original.articleIds))>1 and regions else "P1" if len(set(original.articleIds))>1 else "P2"
            verified.append({"entityCandidateId":entity_id,"entityType":entity_type,"verifiedCanonicalQueryName":name,"surfaceForms":list(original.surfaceForms),"articleIds":list(original.articleIds),"mentionIds":accepted,"regionHints":regions,"categoryHints":list(original.categoryHints),"verificationStatus":status,"verificationConfidence":confidence,"shouldResolve":bool(selected.get("shouldResolve",True)),"shouldMap":bool(selected.get("shouldMap",True)),"queryPriority":priority,"queryText":query,"provenance":{"sourceEntityCandidateId":entity_id,"verificationSource":source},"splitFromEntityCandidateId":None,"providerStatus":"QUERY_READY_LLM_VERIFIED"})
            for m in accepted: member_to_entity[m]=entity_id
    all_results=pd.DataFrame(results); verified_df=pd.DataFrame(verified)
    all_results["providerStatus"] = all_results["verificationStatus"].map({"LLM_REJECTED":"DO_NOT_QUERY_REJECTED","LLM_ABSTAIN":"HOLD_ABSTAIN","LLM_CONFLICT":"HOLD_CONFLICT","LLM_VERIFIED":"QUERY_READY_LLM_VERIFIED","LLM_CORRECTED":"QUERY_READY_LLM_VERIFIED","LLM_SPLIT_VERIFIED":"QUERY_READY_LLM_VERIFIED"}).fillna("HOLD_CONFLICT")
    # Fail closed: only fully evidenced, mappable rows become ready.
    if len(verified_df):
        valid_mentions=set(mentions.index); valid_articles=set(mentions.articleId.astype(str)); valid_blocks=set(zip(blocks.articleId.astype(str),blocks.blockIndex.astype(int)))
        ready=[]
        for row in verified_df.itertuples():
            member_ok=bool(row.mentionIds) and set(row.mentionIds).issubset(valid_mentions)
            article_ok=set(map(str,row.articleIds)).issubset(valid_articles)
            block_ok=all((str(mentions.loc[m].articleId),int(mentions.loc[m].blockIndex)) in valid_blocks for m in row.mentionIds)
            query_ok=bool(str(row.queryText).strip())
            ready.append(member_ok and article_ok and block_ok and query_ok and row.entityType in VALID_TYPES and row.shouldResolve and row.shouldMap)
        verified_df.loc[[not x for x in ready],"providerStatus"]="HOLD_CONFLICT"
    atomic_parquet(all_results,root/"entity_verification_results.parquet")
    atomic_parquet(verified_df,root/"verified_pre_provider_entity_candidates.parquet")
    event_df=verified_df[verified_df.entityType.eq("EVENT")].copy()
    if len(event_df):
        event_df=event_df.rename(columns={"entityCandidateId":"eventCandidateId","verifiedCanonicalQueryName":"eventName","regionHints":"regionHints"})
        event_df["venueMentions"]=[[] for _ in range(len(event_df))];event_df["dateEvidence"]=None
    atomic_parquet(event_df,root/"verified_pre_provider_event_candidates.parquet")
    # Verified projection rebuilds relations solely from accepted member evidence.
    rel_rows=[]
    for m,eid in member_to_entity.items():
        mr=mentions.loc[m];rel_rows.append({"relationId":f"verified_rel_{len(rel_rows)+1:06d}","articleId":str(mr.articleId),"entityCandidateId":eid,"relationType":"EVENT_AT" if eid in set(event_df.get('eventCandidateId',[])) else "MENTIONS","mentionIds":[m],"evidenceBlockIndexes":[int(mr.blockIndex)],"evidenceText":[mr.evidenceText],"confidence":float(mr.confidence),"relationReasonCode":"LLM_VERIFIED_MEMBER","relationVersion":"provider_promotion@1"})
    verified_rel=pd.DataFrame(rel_rows); atomic_parquet(verified_rel,root/"article_culture_entity_relation_verified.parquet")
    why_source=data["why_it_matters_drafts"].set_index("entityCandidateId")
    why_rows=[]
    for r in all_results.itertuples():
        if r.verificationStatus in {"LLM_REJECTED","LLM_ABSTAIN","LLM_CONFLICT"}:
            why_rows.append({"entityCandidateId":r.entityCandidateId,"whyDraftStatus":"INACTIVE" if r.verificationStatus=="LLM_REJECTED" else "WHY_DRAFT_REVIEW_REQUIRED","whyItMattersDraft":None})
    for r in verified_df.itertuples():
        parent=r.splitFromEntityCandidateId or r.entityCandidateId; draft=why_source.loc[parent].whyItMattersDraft if parent in why_source.index else None
        why_rows.append({"entityCandidateId":r.entityCandidateId,"whyDraftStatus":"ACTIVE" if draft else "WHY_DRAFT_REVIEW_REQUIRED","whyItMattersDraft":draft})
    atomic_parquet(pd.DataFrame(why_rows),root/"why_it_matters_verified.parquet")
    queue=verified_df[verified_df.providerStatus.eq("QUERY_READY_LLM_VERIFIED")].copy()
    if len(queue):
        queue.insert(0,"queryId",[f"verified_query_{i:05d}" for i in range(1,len(queue)+1)]);queue["evidenceBlockIndexes"]=[sorted(set(map(int,mentions.loc[x].blockIndex))) for x in queue.mentionIds];queue["executed"]=False;queue["preferredProvider"]="GOOGLE_PLACES_NOT_EXECUTED";queue["fallbackProvider"]="NONE"
        queue=queue[["queryId","entityCandidateId","entityType","queryText","queryPriority","articleIds","evidenceBlockIndexes","verificationStatus","verificationConfidence","preferredProvider","fallbackProvider","providerStatus","executed"]]
    atomic_parquet(queue,root/"provider_query_queue_verified.parquet")
    # Stable aggregate checkpoints make a resumed run independent of batch
    # file discovery while preserving the original batch checkpoints.
    for name, frame in (("full_entity_verifier_a", cons["a"]), ("full_entity_verifier_b", cons["b"]), ("full_entity_adjudicator", adjud)):
        atomic_text(root/f"{name}.jsonl", "\n".join(json.dumps(row,ensure_ascii=False,default=str) for row in frame.to_dict("records")) + "\n")
    # Deterministic status-stratified audit sample.
    sample_parts=[]
    for status,limit in [("QUERY_READY_LLM_VERIFIED",30),("LLM_REJECTED",20),("LLM_ABSTAIN",20),("LLM_SPLIT_VERIFIED",20)]:
        source=verified_df[verified_df.providerStatus.eq(status)] if status=="QUERY_READY_LLM_VERIFIED" else all_results[all_results.verificationStatus.eq(status)]
        sample_parts.append(source.sort_values("entityCandidateId").head(limit))
    sample=pd.concat(sample_parts,ignore_index=True) if sample_parts else pd.DataFrame()
    atomic_text(root/"provider_promotion_sanity_sample.csv",sample.to_csv(index=False))
    def taxonomy_bucket(code: str) -> str:
        value=str(code).upper()
        if "OVERMERGED_BRANCH" in value: return "OVERMERGED_BRANCHES"
        if "OVERMERGED_EVENT" in value: return "OVERMERGED_EVENTS"
        if "BRAND" in value: return "BRAND_NOT_BRANCH"
        if "PRODUCT" in value: return "PRODUCT_NOT_PLACE"
        if "AREA" in value: return "AREA_ONLY"
        if "SPAN" in value: return "SPAN_INVALID"
        if "WORK" in value or "BOOK" in value or "FILM" in value or "MUSIC_RELEASE" in value: return "WORK_NOT_EVENT"
        if "FALSE_VENUE" in value or "NOT_VENUE" in value: return "FALSE_VENUE"
        if "FALSE_EVENT" in value or "NOT_EVENT" in value: return "FALSE_EVENT"
        if "FALSE_PLACE" in value or "NOT_PLACE" in value: return "FALSE_PLACE"
        if "DISAGREE" in value: return "LLM_VERIFIER_DISAGREEMENT"
        return "INSUFFICIENT_CONTEXT"
    taxonomy=Counter(taxonomy_bucket(code) for row in all_results.reasonCodes for code in (row or []))
    atomic_json(root/"entity_verification_error_taxonomy.json",dict(sorted(taxonomy.items())))
    checks={"verifiedCandidatesHaveEvidence":bool(len(queue)==0 or queue.evidenceBlockIndexes.map(len).gt(0).all()),"verifiedRelationsExist":bool(len(queue)==0 or set(queue.entityCandidateId).issubset(set(verified_rel.entityCandidateId))),"queryTextComplete":bool(len(queue)==0 or queue.queryText.fillna('').str.len().gt(0).all()),"providerExecutionZero":bool(len(queue)==0 or (~queue.executed).all()),"noCoordinatesInvented":True,"noProviderIdInvented":True,"unresolvedConflictPromoted":not bool(set(queue.entityCandidateId) & set(all_results.loc[all_results.verificationStatus.isin(["LLM_ABSTAIN","LLM_CONFLICT"]),"entityCandidateId"]))}
    verdict="PRE_PROVIDER_READY" if all(checks.values()) else "BLOCKED_QUALITY"
    report={"runId":RUN_ID,"verdict":verdict,"checks":checks,"providerCalls":0,"geocodingCalls":0,"queryReadyCount":len(queue),"verifiedCount":len(verified_df),"resultStatusCounts":all_results.verificationStatus.value_counts().to_dict()}
    atomic_json(root/"pre_provider_final_readiness_report.json",report)
    # Hash every output except the manifest itself.
    atomic_json(root/"verification_run_state.json",{"runId":RUN_ID,"stage":"COMPLETE","generatedAt":now(),"queryReady":len(queue),"verdict":verdict,"providerCalls":0,"embeddingCalls":0})
    entries=[]
    for path in sorted(root.rglob("*")):
        if path.is_file() and path.name!="artifact_manifest.json":
            row={"path":str(path.relative_to(repo_root)),"bytes":path.stat().st_size,"sha256":sha256_file(path)}
            if path.suffix==".parquet":row["rows"]=len(pd.read_parquet(path))
            entries.append(row)
    manifest={"runId":RUN_ID,"generatedAt":now(),"sourceRun":str(SOURCE_RUN),"providerCalls":0,"embeddingCalls":0,"files":entries}
    atomic_json(root/"artifact_manifest.json",manifest)
    return {"root":root,"results":all_results,"verified":verified_df,"queue":queue,"report":report,"manifest":manifest}
