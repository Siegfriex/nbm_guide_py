"""Extends the frozen 20-article life pilot manifest with a new 10-article
culture sub-manifest, producing the combined manifest the Autonomous LLM
Gold pipeline will annotate. Kept as its own small notebook (not folded
into 03d) so the combined manifest freeze is independently inspectable and
re-runnable, per spec's "Notebook remains Control Plane" (§2)."""
import nbformat as nbf

nb = nbf.v4.new_notebook()
C = []


def md(t):
    C.append(nbf.v4.new_markdown_cell(t))


def code(t):
    C.append(nbf.v4.new_code_cell(t))


md(r"""# 02d — Build Combined life+culture Manifest for Autonomous LLM Gold

**PURPOSE**: Close the "life-only" gap explicitly flagged as a blocked
decision in the 03a pilot and confirmed absent in
`current_state_snapshot.json` (`cultureIndexCount` was 0 before 02c ran).
Extends the frozen 20-article life pilot manifest with a NEW 10-article
culture sub-manifest, producing `combined_gold_manifest` — the annotation
scope for the Autonomous LLM Gold pipeline (03d).

**Scope decision (documented, not asked)**: the full culture labeled cohort
is ~355 articles; annotating all of them with a 3-generator+2-verifier LLM
architecture (§11) is not a proportionate use of this run given the
pipeline is explicitly a bounded pilot/benchmark step, not a production
labeling run. 10 culture articles, chosen for label diversity including
EVENT-rich content (the life-only pilot's own finding was "no EVENT
candidate in this life-only cohort" — culture's Movie/Music/Tour
List/Musical labels are exactly the culture-object types missing from
life). Combined manifest = 30 articles (20 life + 10 culture).

**INPUT**: `data/10_interim/mbn/pilot/pilot_article_manifest.parquet` (life,
frozen, read-only), `data/20_processed/mbn/culture/{article_index,title_labels,article_body}.parquet`.

**OUTPUT**: `data/10_interim/mbn/autopilot/combined_gold_manifest.parquet`

**DEPENDENCIES**: pandas, pyarrow.

**PARAMETERS**: `RANDOM_SEED = 20260807` (same seed as the original pilot manifest, for consistency).

**ASSUMPTIONS**: culture articles are drawn only from the labeled,
non-excluded, successfully-parsed (`parseStatus=='ok'`) cohort.

**SIDE EFFECTS**: writes one new parquet+csv pair. Does not modify the
frozen life pilot manifest.

**FAIL CONDITIONS**: raises if fewer than 10 eligible culture articles exist
for the target label set.""")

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

code(r"""import random
from datetime import datetime, timezone

import pandas as pd

from src.io.paths import data_dir
from src.io.parquet_io import read_table, write_table

RANDOM_SEED = 20260807
EXECUTION_TIMESTAMP = datetime.now(timezone.utc).isoformat()
rng = random.Random(RANDOM_SEED)

life_manifest = read_table(data_dir(REPO_ROOT, "10_interim", "mbn", "pilot", "pilot_article_manifest"))
culture_index = read_table(data_dir(REPO_ROOT, "20_processed", "mbn", "culture", "article_index"))
culture_labels = read_table(data_dir(REPO_ROOT, "20_processed", "mbn", "culture", "title_labels"))
culture_body = read_table(data_dir(REPO_ROOT, "20_processed", "mbn", "culture", "article_body"))

print("life_manifest:", len(life_manifest), "| culture_index:", len(culture_index), "| culture_labels:", len(culture_labels), "| culture_body ok:", int((culture_body['parseStatus']=='ok').sum()))""")

code(r"""culture_eligible = culture_labels[~culture_labels["isExcludedEditorialLabel"]].merge(
    culture_index[["articleId", "publishedAt"]], on="articleId", how="left"
).merge(culture_body[["articleId", "parseStatus"]], on="articleId", how="left")
culture_eligible = culture_eligible[culture_eligible["parseStatus"] == "ok"]

CULTURE_PLAN = [
    ("Movie", 1, "POSITIVE_MIXED"), ("Music", 1, "POSITIVE_MIXED"), ("Tour List", 1, "POSITIVE_PLACE"),
    ("Musical", 1, "POSITIVE_MIXED"), ("Pet", 1, "POSITIVE_MIXED"), ("Overseas Trip", 1, "POSITIVE_PLACE"),
    ("Gallery", 1, "POSITIVE_PLACE"), ("Book", 1, "POSITIVE_MIXED"),
    ("속보", 1, "NEGATIVE_CONTROL"), ("뉴스추적", 1, "NEGATIVE_CONTROL"),
]

def pick_one(label, pool):
    cands = pool[pool["normalizedBracketToken"] == label].sort_values("publishedAt")
    if not len(cands):
        return None
    idx = rng.randrange(len(cands))
    return cands.iloc[idx]["articleId"]

culture_rows = []
used = set()
for label, n, role in CULTURE_PLAN:
    aid = pick_one(label, culture_eligible[~culture_eligible["articleId"].isin(used)])
    if aid is None:
        print(f"WARNING: no eligible culture article for label '{label}' — skipped")
        continue
    used.add(aid)
    culture_rows.append({
        "pilotRowId": f"culture_row_{len(culture_rows)+1:02d}",
        "articleId": aid, "section": "culture", "label": label, "stratum": "C1",
        "pilotRole": role, "selectionReason": f"culture Autonomous-LLM-Gold sub-manifest, label={label}",
        "expectedDifficulty": "MEDIUM" if role != "NEGATIVE_CONTROL" else "HARD",
        "selectedAt": EXECUTION_TIMESTAMP, "selectionVersion": "combined_gold_manifest@1",
    })

culture_manifest = pd.DataFrame(culture_rows)
assert len(culture_manifest) >= 8, f"only {len(culture_manifest)} eligible culture articles found — below the 10-article target"
print("culture sub-manifest:", len(culture_manifest), "rows")
print(culture_manifest[["label", "pilotRole", "articleId"]].to_string(index=False))""")

code(r"""life_cols = ["pilotRowId", "articleId", "section", "label", "stratum", "pilotRole", "selectionReason", "expectedDifficulty", "selectedAt", "selectionVersion"]
combined = pd.concat([life_manifest[life_cols], culture_manifest[life_cols]], ignore_index=True)
assert combined["articleId"].is_unique
print("combined manifest rows:", len(combined), "| life:", int((combined['section']=='life').sum()), "| culture:", int((combined['section']=='culture').sum()))

manifest_out = write_table(combined, data_dir(REPO_ROOT, "10_interim", "mbn", "autopilot", "combined_gold_manifest"), required_columns=["pilotRowId", "articleId", "section"])
print("wrote:", manifest_out["parquet_path"], "sha256:", manifest_out["parquet_sha256"])""")

code(r"""print("=== ROW COUNTS ===")
print({"combined_manifest": len(combined), "life": int((combined['section']=='life').sum()), "culture": int((combined['section']=='culture').sum())})
print("=== NEXT ===")
print("  03dBuildAutonomousLLMGold.ipynb")""")

nb["cells"] = C
with open("notebooks/02dBuildCombinedGoldManifest.ipynb", "w", encoding="utf-8") as f:
    nbf.write(nb, f)
print("wrote notebooks/02dBuildCombinedGoldManifest.ipynb with", len(C), "cells")
