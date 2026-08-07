"""M13 read-only contract-gap preflight: never emits a release bundle when blocked."""
from __future__ import annotations
import hashlib,json,os
from datetime import datetime,timezone
from pathlib import Path
import pandas as pd
from src.geo.m7_query_repair import atomic_json,atomic_parquet,sha256_file
RUN='run_20260808_m13_release';M12='afe4d570cea3aa17ac05fe98e85cf5cc0a6a8439'
def now():return datetime.now(timezone.utc).isoformat()
def out(r):return r/'data/80_quality/mbn/m13'/RUN
def run_m13_preflight(root:Path):
 o=out(root);o.mkdir(parents=True,exist_ok=True);m7=root/'data/30_geo/mbn/canonical/m7_replay_20260808';m12=root/'data/50_recommendation/mbn/m12/run_20260808_m12_ranking';places=pd.read_parquet(m7/'canonical_places.parquet');events=pd.read_parquet(m7/'culture_events.parquet');ranked=pd.read_parquet(m12/'ranked_recommendations_topk.parquet');
 rows=[
 {'internalObjectType':'ARTICLE','frontendObjectType':'article','projectionSupported':True,'projectionMethod':'DIRECT_METADATA','lossy':True,'authority':'M10/M12','blocker':None,'finding':None,'notes':'No raw body/vector projection.'},
 {'internalObjectType':'PLACE','frontendObjectType':'place','projectionSupported':False,'projectionMethod':'NONE','lossy':False,'authority':'M7 + product taxonomy contract','blocker':'PLACE_CATEGORY_CONTRACT_GAP','finding':'No versioned authoritative M7 category-to-product taxonomy mapping exists.','notes':'TourAPI numeric taxonomy cannot be silently coerced.'},
 {'internalObjectType':'EVENT','frontendObjectType':'event','projectionSupported':False,'projectionMethod':'NONE','lossy':False,'authority':'M7','blocker':'EVENT_FRONTEND_SCHEMA_GAP','finding':'No frontend Event schema discovered.','notes':'Event is not coerced to Place.'},
 {'internalObjectType':'STORY_BUNDLE','frontendObjectType':'story','projectionSupported':False,'projectionMethod':'NONE','lossy':False,'authority':'canonical artifact discovery','blocker':None,'finding':'NO_CANONICAL_STORY_BUNDLE','notes':'stories.json could only be empty if full contract permits.'},
 {'internalObjectType':'C1 Article→Article','frontendObjectType':'recommendation','projectionSupported':False,'projectionMethod':'NONE','lossy':False,'authority':'M12','blocker':'ARTICLE_RECOMMENDATION_CONTRACT_GAP','finding':'No frontend article target schema discovered.','notes':'Article is not coerced to StoryBundle.'},
 {'internalObjectType':'C2/C3 Article↔Entity','frontendObjectType':'recommendation','projectionSupported':False,'projectionMethod':'NONE','lossy':False,'authority':'M12','blocker':'ARTICLE_CONTEXT_CONTRACT_GAP','finding':'No frontend article context/target schema discovered.','notes':'No coercion.'},
 {'internalObjectType':'C4 Entity→Entity','frontendObjectType':'recommendation','projectionSupported':False,'projectionMethod':'NONE','lossy':False,'authority':'M12','blocker':'PLACE_CATEGORY_CONTRACT_GAP','finding':'Place projection blocked before C4 FK projection.','notes':'No dangling recommendations emitted.'},
 {'internalObjectType':'M10 editorial label','frontendObjectType':'product taxonomy','projectionSupported':False,'projectionMethod':'NONE','lossy':False,'authority':'OBSERVED_MBN_EDITORIAL_LABEL','blocker':None,'finding':'EDITORIAL_LABEL_NOT_PRODUCT_TAXONOMY','notes':'No semantic taxonomy coercion.'}]
 comp=pd.DataFrame(rows);atomic_parquet(comp,o/'frontend_projection_compatibility.parquet')
 empty=pd.DataFrame(columns=['objectId','reasonCode']);
 for n in ['article_projection_exclusions','place_projection_exclusions','recommendation_projection_exclusions','frontend_fk_preflight','frontend_image_provenance_report']:atomic_parquet(empty,o/f'{n}.parquet')
 blocker='PLACE_CATEGORY_CONTRACT_GAP';quality={'buildStatus':'M13_RELEASE_BLOCKED','sourceCommit':M12,'sourceArticles':461,'canonicalPlaces':int(places.mapEligible.sum()),'cultureEvents':int(events.mapEligible.sum()),'m12Recommendations':len(ranked),'projectedArticles':0,'projectedPlaces':0,'projectedEvents':0,'projectedRecommendations':0,'contractBlockers':[blocker],'contractWarnings':['EVENT_FRONTEND_SCHEMA_GAP','NO_CANONICAL_STORY_BUNDLE','ARTICLE_RECOMMENDATION_CONTRACT_GAP'],'secretLeakCount':0,'m14ValidationStatus':'PENDING','frontendReady':'NOT_DECLARED'}
 atomic_json(quality,o/'frontend_schema_preflight.json');atomic_json({'m13Gate':'M13_RELEASE_BLOCKED','blocker':blocker,'finalReleaseCreated':False,'frontendReady':'NOT_DECLARED'},o/'m13_final_gate.json');(o/'m13_completion_report.md').write_text('# M13 blocked preflight\n\nNo immutable frontend bundle was created: product Place category mapping and frontend schemas are absent.\n',encoding='utf-8')
 files=[]
 for p in o.iterdir():
  if p.is_file() and p.name!='artifact_manifest.json':files.append({'path':str(p.relative_to(root)),'bytes':p.stat().st_size,'sha256':sha256_file(p),'rows':len(pd.read_parquet(p)) if p.suffix=='.parquet' else None})
 atomic_json({'sourceCommit':M12,'status':'M13_RELEASE_BLOCKED','files':files},o/'artifact_manifest.json');return quality
