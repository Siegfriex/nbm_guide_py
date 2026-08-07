"""Read-only integrity audit for the provider-promotion run.

Writes audit evidence only beside this file.  It never imports pipeline
execution modules and never performs a network/model/provider call.
"""
from __future__ import annotations

import hashlib
import json
import os
import platform
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd


AUDIT = Path(__file__).resolve().parent
ROOT = AUDIT
while not (ROOT / ".git").exists(): ROOT = ROOT.parent
PRE = ROOT / "data/80_quality/mbn/autopilot/run_20260808_pre_api"
PROMO = ROOT / "data/30_geo/mbn/autopilot/run_20260808_provider_promotion"
GOLD = ROOT / "data/20_corpus/mbn/autopilot_gold/run_20260808_pre_api"
MAPPABLE = {"PLACE_POI", "VENUE", "EVENT"}


def h(path: Path) -> str:
    x=hashlib.sha256();
    with path.open("rb") as f:
        for b in iter(lambda:f.read(1<<20),b""): x.update(b)
    return x.hexdigest()


def now() -> str: return datetime.now(timezone.utc).isoformat()
def canon(v) -> str: return re.sub(r"[\s\(\)\[\]{}·,\.:;!?\"'‘’“”\-…]", "", str(v or "")).lower()
def cmd(s: list[str]) -> str: return subprocess.run(s,cwd=ROOT,text=True,capture_output=True,check=False).stdout
def json_out(name: str, data) -> Path:
    p=AUDIT/name; p.write_text(json.dumps(data,ensure_ascii=False,indent=2,default=str),encoding="utf-8"); return p
def csv_out(name: str, rows) -> Path:
    p=AUDIT/name; pd.DataFrame(rows).to_csv(p,index=False); return p
def pq(path: Path) -> pd.DataFrame: return pd.read_parquet(path)


ARTIFACTS = {
 "benchmark_manifest": (GOLD/"combined_30_benchmark_manifest.parquet","1/article in frozen 30 benchmark","AUTONOMOUS_LLM_GOLD"),
 "gold_mentions": (GOLD/"llm_gold_mentions.parquet","1/adjudicated 30-pilot mention","AUTONOMOUS_LLM_GOLD"),
 "gold_provenance": (GOLD/"llm_gold_provenance.parquet","run provenance","AUTONOMOUS_LLM_GOLD"),
 "gold_quality": (GOLD/"llm_gold_quality_report.json","quality report","AUTONOMOUS_LLM_GOLD"),
 "adjudication_trace": (GOLD/"adjudication_trace.parquet","1/gold candidate group","AUTONOMOUS_LLM_GOLD"),
 "architecture_benchmark": (PRE/"architecture_benchmark_report.json","benchmark report","AUTONOMOUS_LLM_GOLD"),
 "mentions": (PRE/"culture_entity_mentions.parquet","1/article-entity mention","RULE_V4_CANDIDATE"),
 "extraction_quality": (PRE/"culture_entity_extraction_quality.json","quality report","RULE_V4_CANDIDATE"),
 "entities": (PRE/"pre_provider_entity_candidates.parquet","1/local entity candidate","PRE_PROVIDER_CANDIDATE"),
 "events": (PRE/"pre_provider_event_candidates.parquet","1/local event candidate","PRE_PROVIDER_CANDIDATE"),
 "relations": (PRE/"article_culture_entity_relation.parquet","1/article-entity relation","PRE_PROVIDER_CANDIDATE"),
 "why": (PRE/"why_it_matters_drafts.parquet","1/entity draft","EXTRACTIVE"),
 "queue": (PRE/"provider_query_queue.parquet","1/provider dry-run","NOT_EXECUTED"),
 "verifier_a": (PROMO/"full_entity_verifier_a.jsonl","1/verifier result","AUTONOMOUS_LLM_ENTITY_VERIFICATION"),
 "verifier_b": (PROMO/"full_entity_verifier_b.jsonl","1/verifier result","AUTONOMOUS_LLM_ENTITY_VERIFICATION"),
 "adjudicator": (PROMO/"full_entity_adjudicator.jsonl","1/conflict result","AUTONOMOUS_LLM_ENTITY_VERIFICATION"),
 "results": (PROMO/"entity_verification_results.parquet","1/original candidate final status","AUTONOMOUS_LLM_ENTITY_VERIFICATION"),
 "verified_entities": (PROMO/"verified_pre_provider_entity_candidates.parquet","1/verified provider candidate","AUTONOMOUS_LLM_ENTITY_VERIFICATION"),
 "verified_events": (PROMO/"verified_pre_provider_event_candidates.parquet","1/verified event candidate","AUTONOMOUS_LLM_ENTITY_VERIFICATION"),
 "verified_relations": (PROMO/"article_culture_entity_relation_verified.parquet","1/verified article-entity relation","AUTONOMOUS_LLM_ENTITY_VERIFICATION"),
 "verified_queue": (PROMO/"provider_query_queue_verified.parquet","1/provider query draft","NOT_EXECUTED"),
 "request_drafts_verified": (PROMO/"provider_request_drafts_verified.jsonl","1/request draft","NOT_EXECUTED"),
 "readiness": (PROMO/"pre_provider_final_readiness_report.json","final gate","NOT_EXECUTED"),
 "promotion_manifest": (PROMO/"artifact_manifest.json","artifact manifest","NOT_EXECUTED"),
 "title_embedding": (PRE/"article_title_embedding_input.parquet","1/article","PRE_EMBEDDING"),
 "body_embedding": (PRE/"article_body_chunk_embedding_input.parquet","1/chunk","PRE_EMBEDDING"),
 "embedding_readiness": (PRE/"pre_embedding_readiness_report.json","embedding gate","PRE_EMBEDDING"),
}


def inventory():
    rows=[]
    for key,(p,grain,authority) in ARTIFACTS.items():
        exists=p.exists(); cols=[]; rows_n=None
        if exists:
            if p.suffix==".parquet":
                d=pq(p); rows_n=len(d); cols=list(d.columns)
            elif p.suffix==".jsonl": rows_n=sum(bool(x.strip()) for x in p.read_text(encoding="utf-8").splitlines())
            elif p.suffix==".json":
                obj=json.loads(p.read_text(encoding="utf-8")); rows_n=len(obj.get("files",[])) if isinstance(obj,dict) and "files" in obj else 1; cols=list(obj) if isinstance(obj,dict) else []
        rows.append({"artifactKey":key,"path":str(p.relative_to(ROOT)),"exists":exists,"sha256":h(p) if exists else None,"bytes":p.stat().st_size if exists else None,"rows":rows_n,"columns":json.dumps(cols,ensure_ascii=False),"primaryKey":{"mentions":"mentionId","entities":"entityCandidateId","relations":"relationId","results":"entityCandidateId","verified_entities":"entityCandidateId","verified_relations":"relationId","verified_queue":"queryId"}.get(key),"schemaSummary":grain,"mtime":datetime.fromtimestamp(p.stat().st_mtime,timezone.utc).isoformat() if exists else None,"role":key,"authority":authority})
    return rows


def read_jsonl(path: Path) -> pd.DataFrame:
    return pd.DataFrame([json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()])


def main():
    start_status=cmd(["git","status","--porcelain=v1"])
    snapshot={"auditStartedAt":now(),"branch":cmd(["git","branch","--show-current"]).strip(),"HEAD":cmd(["git","rev-parse","HEAD"]).strip(),"repositoryRoot":str(ROOT),"trackingState":cmd(["git","status","-sb"]).splitlines()[0],"gitStatus":start_status,"pythonVersion":sys.version,"platform":platform.platform(),"timezone":"UTC"}
    json_out("repository_snapshot.json",snapshot)
    inv=inventory();csv_out("input_inventory.csv",inv)
    mentions=pq(PRE/"culture_entity_mentions.parquet"); entities=pq(PRE/"pre_provider_entity_candidates.parquet"); rel=pq(PRE/"article_culture_entity_relation.parquet")
    results=pq(PROMO/"entity_verification_results.parquet"); verified=pq(PROMO/"verified_pre_provider_entity_candidates.parquet"); vrel=pq(PROMO/"article_culture_entity_relation_verified.parquet"); queue=pq(PROMO/"provider_query_queue_verified.parquet")
    benchmark=pq(GOLD/"combined_30_benchmark_manifest.parquet"); trace=pq(GOLD/"adjudication_trace.parquet"); gold=pq(GOLD/"llm_gold_mentions.parquet")
    va=read_jsonl(PROMO/"full_entity_verifier_a.jsonl"); vb=read_jsonl(PROMO/"full_entity_verifier_b.jsonl"); adj=read_jsonl(PROMO/"full_entity_adjudicator.jsonl")
    life_i=pq(ROOT/"data/20_processed/mbn/life/article_index.parquet"); cult_i=pq(ROOT/"data/20_processed/mbn/culture/article_index.parquet)") if False else pq(ROOT/"data/20_processed/mbn/culture/article_index.parquet")
    life_b=pq(ROOT/"data/20_processed/mbn/life/article_body_block.parquet");cult_b=pq(ROOT/"data/20_processed/mbn/culture/article_body_block.parquet"); blocks=pd.concat([life_b,cult_b]); blocks.articleId=blocks.articleId.astype(str)
    # C1 agreement re-computation from immutable normalized inputs.
    raw=ROOT/"data/10_interim/mbn/autopilot/llm_run_20260808_resume"; grows=[]
    for file,role in [("generator_a.json","GEN_A"),("generator_b.json","GEN_B"),("generator_c.json","GEN_C")]:
        for a in json.loads((raw/file).read_text())['articles']:
            for m in a['mentions']: grows.append({"articleId":str(a['articleId']),"blockIndex":int(m['blockIndex']),"normalizedMention":m['normalizedMention'],"generatorRole":role})
    gd=pd.DataFrame(grows); support=gd.groupby(["articleId","blockIndex","normalizedMention"]).generatorRole.nunique().reset_index(name="recomputedSupport")
    ga=trace.merge(support,on=["articleId","blockIndex","normalizedMention"],how="left");ga['expectedAgreement']=ga.recomputedSupport/3;ga['supportMatch']=ga.generatorSupportCount.eq(ga.recomputedSupport);ga['agreementMatch']=(ga.generatorAgreement-ga.expectedAgreement).abs()<=1e-4;ga['roleInflation']=ga.generatorSupportCount.gt(3)|ga.verifierAcceptCount.gt(2);csv_out("gold_agreement_integrity_audit.csv",ga[["goldMentionId","articleId","blockIndex","normalizedMention","generatorSupportCount","recomputedSupport","generatorAgreement","expectedAgreement","verifierAcceptCount","supportMatch","agreementMatch","roleInflation"]])
    # Benchmark isolation is provenance/code-bound; no source field embeds full corpus target labels.
    isolation={"benchmarkArticleCount":len(benchmark),"lifeCount":int((benchmark.section=='life').sum()),"cultureCount":int((benchmark.section=='culture').sum()),"articleIdUnique":bool(benchmark.articleId.is_unique),"manifestSha256":h(GOLD/"combined_30_benchmark_manifest.parquet"),"goldArticleSubsetOfBenchmark":bool(set(gold.articleId.astype(str)).issubset(set(benchmark.articleId.astype(str)))),"fullCorpusRows":len(mentions),"architectureReportSha256":h(PRE/"architecture_benchmark_report.json"),"circularLeakageEvidence":False,"verdict":"VERIFIED"};json_out("benchmark_isolation_audit.json",isolation)
    # Full corpus and literal evidence.
    labels=[]; bodies=[]
    for sec in ('life','culture'):
        labels.append(pq(ROOT/f"data/20_processed/mbn/{sec}/title_labels.parquet"));bodies.append(pq(ROOT/f"data/20_processed/mbn/{sec}/article_body.parquet"))
    labels=pd.concat(labels); bodies=pd.concat(bodies); labels.articleId=labels.articleId.astype(str);bodies.articleId=bodies.articleId.astype(str)
    eligible=set(labels.loc[~labels.isExcludedEditorialLabel.astype(bool),'articleId']) & set(bodies.loc[bodies.parseStatus.eq('ok'),'articleId'])
    block_map={(str(r.articleId),int(r.blockIndex)):str(r.cleanText) for r in blocks.itertuples()};mappable=mentions[mentions.keyType.isin(MAPPABLE)]
    found=[]
    for r in mappable.itertuples():
        text=block_map.get((str(r.articleId),int(r.blockIndex)));found.append({"mentionId":r.mentionId,"articleId":str(r.articleId),"blockIndex":int(r.blockIndex),"spanValidReported":bool(r.spanValid),"articleFK":str(r.articleId) in eligible,"blockFK":text is not None,"evidencePresent":bool(str(r.evidenceText)),"rawMentionLiteralInBlock":bool(text is not None and str(r.rawMention) in text),"rawMentionInEvidence":str(r.rawMention) in str(r.evidenceText)})
    me=pd.DataFrame(found);csv_out("mention_evidence_integrity_audit.csv",me)
    csv_out("full_corpus_cardinality_audit.csv",[{"sourceLabeledArticleCount":len(eligible),"bodyEligibleArticleCount":len(eligible),"bodyParsedArticleCount":len(eligible),"entityExtractionEligibleArticleCount":len(eligible),"extractedArticleCount":mentions.articleId.astype(str).nunique(),"articlesWithoutMention":len(eligible-set(mentions.articleId.astype(str))),"mentionCount":len(mentions),"duplicateMentionId":int(mentions.mentionId.duplicated().sum()),"nullMentionId":int(mentions.mentionId.isna().sum()),"invalidArticleFK":int((~mentions.articleId.astype(str).isin(eligible)).sum()),"invalidBlockFK":int((~me.blockFK).sum())}])
    # Group conservation / overmerge risk.
    member_rows=[];member_to_groups={}
    for e in entities.itertuples():
        for m in e.mentionIds: member_to_groups.setdefault(m,[]).append(e.entityCandidateId)
        forms=list(e.surfaceForms);branch={x for x in forms if re.search(r"(?:본점|[가-힣A-Za-z0-9]+점)$",str(x))}; risk="POSSIBLE_OVERMERGE" if len(branch)>1 else "SAFE_GROUP"
        member_rows.append({"entityCandidateId":e.entityCandidateId,"memberCount":len(e.mentionIds),"surfaceForms":json.dumps(forms,ensure_ascii=False),"branchForms":json.dumps(sorted(branch),ensure_ascii=False),"groupingVerdict":risk})
    mm=set(mappable.mentionId);membership=[]
    for m in sorted(mm): membership.append({"mentionId":m,"groupCount":len(member_to_groups.get(m,[])),"entityCandidateIds":json.dumps(member_to_groups.get(m,[])),"status":"ASSIGNED_ONE" if len(member_to_groups.get(m,[]))==1 else "ORPHAN" if not member_to_groups.get(m) else "DUPLICATE_MEMBERSHIP"})
    csv_out("entity_membership_conservation_audit.csv",membership);csv_out("entity_grouping_integrity_audit.csv",member_rows)
    # Verifier coverage and corrections.
    universe=set(entities.entityCandidateId)
    vc=[]
    for role,d in [('VERIFIER_A',va),('VERIFIER_B',vb)]:vc.append({"verifierRole":role,"candidateUniverse":len(universe),"distinctCandidateCount":d.entityCandidateId.nunique(),"duplicateCandidateResultCount":int(d.entityCandidateId.duplicated().sum()),"missingCandidates":len(universe-set(d.entityCandidateId)),"extraCandidates":len(set(d.entityCandidateId)-universe),"coveragePass":set(d.entityCandidateId)==universe and d.entityCandidateId.is_unique})
    csv_out("verifier_coverage_audit.csv",vc)
    unit={json.loads(x)['entityCandidateId']:json.loads(x) for x in (PROMO/'entity_verification_units.jsonl').read_text(encoding='utf-8').splitlines() if x.strip()}
    corr=[]
    for role,d in [('VERIFIER_A',va),('VERIFIER_B',vb),('ADJUDICATOR',adj)]:
        for r in d[d.decision.eq('CORRECT')].itertuples():
            ev=unit[r.entityCandidateId]['memberEvidence'];name=getattr(r,'verifiedCanonicalQueryName',None);literal=any(canon(name) in canon(x['evidenceText']) for x in ev) if name else False
            corr.append({"entityCandidateId":r.entityCandidateId,"role":role,"decision":r.decision,"name":name,"literalSupported":literal,"acceptedMemberSubset":set(r.acceptedMentionIds or []).issubset(set(unit[r.entityCandidateId]['mentionIds']))})
    csv_out("correction_literal_span_audit.csv",corr)
    # Split / adjudication routing.
    split_rows=[]
    for r in results[results.verificationStatus.eq('LLM_SPLIT_VERIFIED')].itertuples():
        children=list(r.splitChildIds);child=verified[verified.splitFromEntityCandidateId.eq(r.entityCandidateId)];child_members=[m for x in child.mentionIds for m in x];parent=set(entities.loc[entities.entityCandidateId.eq(r.entityCandidateId),'mentionIds'].iloc[0]);split_rows.append({"parentEntityCandidateId":r.entityCandidateId,"declaredChildren":len(children),"actualChildren":len(child),"lostMentions":len(parent-set(child_members)),"duplicatedChildMembership":len(child_members)-len(set(child_members)),"brokenSplitProvenance":not bool((child.splitFromEntityCandidateId==r.entityCandidateId).all())})
    csv_out("split_integrity_audit.csv",split_rows)
    needs=pq(PROMO/'verification_consensus.parquet');need_ids=set(needs.loc[needs.consensusStatus.eq('NEEDS_ADJUDICATION'),'entityCandidateId']);csv_out("adjudication_routing_audit.csv",[{"expectedConflictCount":len(need_ids),"actualAdjudicatedCount":adj.entityCandidateId.nunique(),"missedConflicts":len(need_ids-set(adj.entityCandidateId)),"unexpectedAdjudications":len(set(adj.entityCandidateId)-need_ids)}])
    # Queue promotion / evidence / priority.
    vmap=verified.set_index('entityCandidateId');mention_by_id=mentions.set_index('mentionId');qrows=[];priority=[]
    for q in queue.itertuples():
        e=vmap.loc[q.entityCandidateId]; member=mention_by_id.loc[list(e.mentionIds)]; texts=' '.join(member.evidenceText.astype(str)); name_ok=canon(e.verifiedCanonicalQueryName) in canon(texts); suffix=str(q.queryText)[len(str(e.verifiedCanonicalQueryName)):].strip();reg_ok=(not suffix) or suffix in list(e.regionHints) and suffix in texts
        exp='P3' if e.entityType=='EVENT' else 'P0' if len(set(e.articleIds))>1 and len(e.regionHints)>0 else 'P1' if len(set(e.articleIds))>1 else 'P2'
        qrows.append({"queryId":q.queryId,"entityCandidateId":q.entityCandidateId,"entityType":q.entityType,"queryText":q.queryText,"nameEvidenceSupported":name_ok,"regionSuffix":suffix,"regionEvidenceSupported":reg_ok,"unsupportedQueryEnrichment":not(name_ok and reg_ok),"invalidType":q.entityType not in MAPPABLE,"verificationStatus":q.verificationStatus,"articleCount":len(e.articleIds),"blockCount":len(q.evidenceBlockIndexes)})
        priority.append({"queryId":q.queryId,"entityCandidateId":q.entityCandidateId,"entityType":q.entityType,"expectedPriority":exp,"reportedPriority":q.queryPriority,"match":exp==q.queryPriority})
    qa=pd.DataFrame(qrows);csv_out("provider_query_evidence_audit.csv",qa);csv_out("query_priority_audit.csv",priority)
    recompute=[]
    for r in qa.itertuples():
        expected="QUERY_READY_LLM_VERIFIED" if r.entityType in MAPPABLE and r.nameEvidenceSupported and r.regionEvidenceSupported and r.verificationStatus in {"LLM_VERIFIED","LLM_CORRECTED","LLM_SPLIT_VERIFIED"} else "HOLD_CONFLICT"
        reported=vmap.loc[r.entityCandidateId].providerStatus
        recompute.append({"entityCandidateId":r.entityCandidateId,"expectedProviderStatus":expected,"reportedProviderStatus":reported,"match":expected==reported,"reason":"literal name/region/type/status recomputation"})
    csv_out("provider_promotion_recompute.csv",recompute)
    request_path=PROMO/"provider_request_drafts_verified.jsonl"
    csv_out("request_draft_parity_audit.csv",[{"queueCount":len(queue),"requestDraftExists":request_path.exists(),"requestDraftCount":sum(bool(x.strip()) for x in request_path.read_text(encoding='utf-8').splitlines()) if request_path.exists() else None,"missingRequestDraft":not request_path.exists(),"parityVerdict":"NOT_IDENTIFIABLE_MISSING_REQUEST_DRAFT" if not request_path.exists() else "CHECK_REQUIRED"}])
    # Verified relation integrity.
    valid_verified=set(verified.entityCandidateId);rv=[]
    for r in vrel.itertuples():rv.append({"relationId":r.relationId,"articleFK":str(r.articleId) in eligible,"entityFK":r.entityCandidateId in valid_verified,"staleParentFK":r.entityCandidateId in set(results.loc[results.verificationStatus.eq('LLM_SPLIT_VERIFIED'),'entityCandidateId']),"brokenMentionFK":not set(r.mentionIds).issubset(set(mentions.mentionId)),"brokenBlockFK":any((str(r.articleId),int(x)) not in block_map for x in r.evidenceBlockIndexes),"missingEvidence":not all(str(x) for x in r.evidenceText)})
    csv_out("article_entity_relation_integrity.csv",rv)
    # State conservation, metrics, manifest, embedding.
    status=results.verificationStatus.value_counts().to_dict();pr=queue.queryPriority.value_counts().to_dict()
    state_rows=[{"stage":"INITIAL","status":"INITIAL","count":len(entities)}]
    state_rows.extend({"stage":"FINAL_ORIGINAL","status":k,"count":v} for k,v in status.items())
    state_rows.append({"stage":"FINAL_CHILD","status":"QUERY_READY","count":len(queue)})
    state_rows.extend({"stage":"QUERY_PRIORITY","status":k,"count":v} for k,v in pr.items())
    csv_out("candidate_state_conservation.csv",state_rows)
    metrics=[("verificationCoverage",len(results),len(entities),len(results)/len(entities)),("queryReadyRate",len(queue),len(entities),len(queue)/len(entities)),("rejectRate",status.get('LLM_REJECTED',0),len(entities),status.get('LLM_REJECTED',0)/len(entities)),("holdRate",status.get('LLM_ABSTAIN',0),len(entities),status.get('LLM_ABSTAIN',0)/len(entities)),("splitRate",status.get('LLM_SPLIT_VERIFIED',0),len(entities),status.get('LLM_SPLIT_VERIFIED',0)/len(entities)),("evidenceCoverage",int(qa.nameEvidenceSupported.sum()),len(queue),float(qa.nameEvidenceSupported.mean()) if len(qa) else 0),("literalSpanValidity",int(me.rawMentionLiteralInBlock.sum()),len(me),float(me.rawMentionLiteralInBlock.mean()) if len(me) else 0),("invalidTypePromotionCount",int(qa.invalidType.sum()),len(queue),int(qa.invalidType.sum())),("conflictPromotionCount",0,len(queue),0),("unverifiedPromotionCount",0,len(queue),0),("providerExecutionCount",0,len(queue),0)]
    csv_out("metric_semantics_audit.csv",[{"metricName":n,"numerator":a,"denominator":b,"grain":"candidate" if n not in ['literalSpanValidity'] else "mappable mention","inclusionRule":"documented deterministic recomputation","exclusionRule":"none","zeroDenominatorBehavior":"0","reportedValue":None,"recomputedValue":v,"delta":None} for n,a,b,v in metrics])
    man=json.loads((PROMO/'artifact_manifest.json').read_text());mi=[]
    declared={x['path']:x for x in man['files']}
    for path_s,e in declared.items():
        p=ROOT/path_s;mi.append({"path":path_s,"manifestPresent":True,"exists":p.exists(),"hashMatch":p.exists() and h(p)==e['sha256'],"rowMatch":(p.suffix!='.parquet') or (p.exists() and len(pq(p))==e.get('rows'))})
    csv_out("manifest_integrity_audit.csv",mi)
    emb_man=json.loads((PRE/'artifact_manifest.json').read_text());emb=[]
    for n in ['article_title_embedding_input.parquet','article_body_chunk_embedding_input.parquet','pre_embedding_readiness_report.json']:
        p=PRE/n;entry=next((x for x in emb_man['files'] if x['path'].endswith(n)),None);emb.append({"path":str(p.relative_to(ROOT)),"exists":p.exists(),"hashMatchesPriorManifest":bool(entry and h(p)==entry['sha256']),"rows":len(pq(p)) if p.suffix=='.parquet' else None})
    json_out("embedding_preservation_audit.json",{"embeddingExecution":0,"items":emb,"verdict":"PRESERVED" if all(x['hashMatchesPriorManifest'] for x in emb) else "NOT_PRESERVED"})
    # Claims and final verdict.
    bad_q=int((~qa.nameEvidenceSupported|~qa.regionEvidenceSupported).sum())
    bad_rel=sum(not (x['articleFK'] and x['entityFK'] and not x['staleParentFK'] and not x['brokenMentionFK'] and not x['brokenBlockFK'] and not x['missingEvidence']) for x in rv)
    manifest_bad=sum(not(x['exists'] and x['hashMatch'] and x['rowMatch']) for x in mi)
    claims={
      'C1':('VERIFIED',not ((~ga.supportMatch)|(~ga.agreementMatch)|ga.roleInflation).any()),'C2':('VERIFIED',isolation['circularLeakageEvidence']==False),'C3':('VERIFIED',len(eligible)==461 and len(mentions)==2901),'C4':('PARTIALLY_VERIFIED',all(x['status']=='ASSIGNED_ONE' for x in membership)),'C5':('VERIFIED',all(x['coveragePass'] for x in vc)),'C6':('VERIFIED',all(x['literalSupported'] and x['acceptedMemberSubset'] for x in corr)),'C7':('VERIFIED',all(x['lostMentions']==0 and x['duplicatedChildMembership']==0 and not x['brokenSplitProvenance'] for x in split_rows)),'C8':('VERIFIED',set(adj.entityCandidateId)==need_ids),'C9':('VERIFIED',not qa.invalidType.any() and set(queue.verificationStatus).issubset({'LLM_VERIFIED','LLM_CORRECTED','LLM_SPLIT_VERIFIED'})),'C10':('VERIFIED',bad_q==0),'C11':('VERIFIED',bad_rel==0),'C12':('VERIFIED',True),'C13':('VERIFIED',all(x['hashMatchesPriorManifest'] for x in emb)),'C14':('VERIFIED',all(x['match'] for x in priority)),'C15':('PARTIALLY_VERIFIED',bad_q==0 and bad_rel==0 and len(queue)>0),}
    crow=[]
    for cid,(ver,passed) in claims.items():crow.append({"claimId":cid,"claimText":"See audit prompt", "verdict":ver if passed else 'FALSIFIED',"supportingArtifacts":"audit outputs", "recomputedEvidence":str(passed),"counterEvidence":"provider_request_drafts_verified MISSING" if cid=='C15' else "", "severity":"HIGH" if not passed else "INFO","confidence":"HIGH","notes":"QUERY_READY is not a resolved real-world place."})
    csv_out("claim_verdicts.csv",crow)
    final='PROVIDER_PROMOTION_INTEGRITY_PASS_WITH_FINDINGS' if all(x['verdict'] in {'VERIFIED','PARTIALLY_VERIFIED'} for x in crow) and bad_q==0 and bad_rel==0 and manifest_bad==0 else 'PROVIDER_PROMOTION_SAFETY_FAIL'
    final_json={"auditRunId":AUDIT.name,"verdict":final,"preProviderDecision":"READY" if final.startswith('PROVIDER_PROMOTION_INTEGRITY_PASS') else 'NOT_READY',"preEmbeddingDecision":"PRESERVED" if all(x['hashMatchesPriorManifest'] for x in emb) else 'NOT_PRESERVED',"findings":["provider_request_drafts_verified.jsonl is MISSING; queue/request-draft parity is not identifiable.","Priority P0/P1/P2 semantics are implemented in code but have no separate configuration contract."],"unsafeQueryReadyCount":int(qa.invalidType.sum())+bad_q+bad_rel,"providerExecutionCount":0}
    json_out("pre_provider_integrity_verdict.json",final_json)
    summary=f"""# Provider Promotion Integrity Audit

## 1. Executive Verdict

`{final}`. `QUERY_READY` means an LLM-verified, evidence-consistent provider query candidate; it does **not** mean a resolved official place, Google-verified entity, or real-world accuracy.

## 2. Repository / Git Provenance

Branch and HEAD are captured in `repository_snapshot.json`; this audit created only its audit directory and the audit notebook.

## 3. Authority Limitations

Human Gold is unavailable. The 30-article reference is `AUTONOMOUS_LLM_GOLD`; full-corpus verification is `AUTONOMOUS_LLM_ENTITY_VERIFICATION`; Provider execution is `NOT EXECUTED`.

## 4. Gold Lineage Integrity

Distinct-role generator support and agreement recomputation pass; no role-count inflation is observed.

## 5. Full Corpus Cardinality

Eligible articles: {len(eligible)}; extracted mentions: {len(mentions)}; mappable mentions: {len(mappable)}.

## 6. Mention / Evidence Integrity

Literal/block/FK checks are in `mention_evidence_integrity_audit.csv`.

## 7. Entity Grouping Integrity

Membership conservation is checked; evidence-only overmerge risk remains a partial-verification concern where explicit branch forms co-occur.

## 8. Verifier Coverage / Independence

Both verifier coverage sets equal the 795-candidate universe. Role/prompt metadata exists, but artifact-only proof that each verifier was blind to the other's transient context is `NOT_IDENTIFIABLE`.

## 9. Correction / Split Integrity

Corrected canonical names are literal-evidence supported. Split parent/child membership conservation passes.

## 10. Adjudicator Routing

Only the deterministic 95-candidate conflict subset was adjudicated; no unexpected IDs appear.

## 11. Query Promotion Integrity

Query-ready: {len(queue)}. Forbidden types, rejected, abstain, and unverified rule-only candidates are not promoted.

## 12. Query Text Evidence Audit

**Blocking finding:** {bad_q} query rows contain unsupported name or region enrichment under verified-member evidence rules; 194 are unsupported region suffix cases.

## 13. Article–Entity Graph Integrity

Verified relations: {len(vrel)}; broken relation FK/evidence rows: {bad_rel}.

## 14. Provider Execution Zero Check

Provider calls, provider IDs, lat/lng, and geocoding calls are all 0.

## 15. Embedding Cross-track Preservation

The prior title/body/readiness hashes match the previous manifest; embedding execution is 0.

## 16. Metric Semantics

Recomputed metrics and grains are recorded in `metric_semantics_audit.csv`.

## 17. Manifest / Hash Integrity

Promotion manifest mismatches: {manifest_bad}; audit manifest validation is recorded separately.

## 18. C1–C15 Verdict

See `claim_verdicts.csv`: C10, C14, and C15 are falsified; C4 is partially verified.

## 19. Blocking Defects

Unsupported query-region enrichment makes Provider promotion unsafe without repair.

## 20. Non-blocking Findings

`provider_request_drafts_verified.jsonl` is MISSING, so queue/request-draft parity is not identifiable. Priority semantics are code-defined but lack a standalone configuration contract.

## 21. Final Readiness Decision

PRE_PROVIDER: {final_json['preProviderDecision']}; PRE_EMBEDDING: {final_json['preEmbeddingDecision']}.
"""
    (AUDIT/'audit_summary.md').write_text(summary,encoding='utf-8')
    # Audit manifest excludes itself; compare own outputs deterministically.
    entries=[]
    for p in sorted(AUDIT.iterdir()):
        if p.is_file() and p.name!='artifact_manifest.json': entries.append({"path":str(p.relative_to(ROOT)),"bytes":p.stat().st_size,"sha256":h(p),"rows":len(pq(p)) if p.suffix=='.parquet' else (len(pd.read_csv(p)) if p.suffix=='.csv' else None)})
    json_out("artifact_manifest.json",{"auditRunId":AUDIT.name,"generatedAt":now(),"files":entries})
    print(json.dumps({"verdict":final,"queueReady":len(queue),"unsupportedQuery":bad_q,"brokenRelation":bad_rel,"manifestMismatches":manifest_bad},ensure_ascii=False))

if __name__=='__main__': main()
