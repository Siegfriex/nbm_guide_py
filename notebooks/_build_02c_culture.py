"""Generates notebooks/02cIngestCultureCorpus.ipynb — the culture-section
counterpart of 02a/02b/03 (index freeze -> label normalize -> body collect),
combined into one notebook since the logic is proven and only parameterized
by section='culture'. Part of the MBN LOCAL DATA AUTOPILOT corpus-completion
step (life+culture is required before Autonomous LLM Gold)."""
import nbformat as nbf

nb = nbf.v4.new_notebook()
C = []


def md(text):
    C.append(nbf.v4.new_markdown_cell(text))


def code(text):
    C.append(nbf.v4.new_code_cell(text))


md(r"""# 02c — Ingest Culture Corpus (index freeze + label normalize + body collect)

**PURPOSE**: Close the corpus-completion gap flagged in
`data/80_quality/mbn/autopilot/current_state_snapshot.json`
(`cultureIndexCount=0`) — bring the culture section into the same frozen,
validated state life already has, using the exact same proven logic
(`src/parsing/mbn_index_parser.py`, `src/collection/mbn_article_collector.py`),
parameterized by `section="culture"`.

**INPUT**: `crawl/mbn_culture_label_survey.json` (pre-repo prototype
crawl, 1197 articles / 360 labeled / 12026-01-01..2026-08-07 — same
provenance pattern as the life ingestion in 02a).

**OUTPUT**:
- `data/00_raw/mbn/culture/index/mbn_culture_label_survey.source.json` (frozen copy)
- `data/00_raw/mbn/culture/articles/{articleId}.html` (raw HTML, one file per collected article — collection SKIPS any article whose raw file already exists, unlike the life 03 notebook's always-refetch behavior flagged as RAW_HTML_DRIFT in the state snapshot)
- `data/20_processed/mbn/culture/{article_index,title_labels,article_body,article_body_block,article_authors}.{parquet,csv}`
- `data/10_interim/mbn/culture/fetch_attempts.{parquet,csv}`
- `data/80_quality/mbn/culture/*_report.json`

**DEPENDENCIES**: pandas, pyarrow, requests, beautifulsoup4, lxml,
`src.parsing.*`, `src.collection.*`, `src.validation.checks`.

**PARAMETERS**: `SECTION="culture"`, cohort = labeled AND not excluded
(per `config/label_normalization.yaml`, extended in this task with 4 new
culture-specific alias pairs — 굿모닝 문화/굿모닝문화, Travel NEws/Travel News,
OVERSEAS TRIP/Overseas Trip, BOOK/Book).

**ASSUMPTIONS**: no culture label matches the life-specific "반론보도"
legal-notice exclusion; culture's label set was inspected and no equivalent
legal-notice label was found — none is excluded in this run beyond what the
shared config already lists.

**SIDE EFFECTS**: makes up to ~355 outbound HTTP GET requests (labeled,
non-excluded culture cohort), rate-limited (~0.4-0.7s/request, same
convention as 03). Writes only under `data/*/mbn/culture/` — never touches
`data/*/mbn/life/`.

**FAIL CONDITIONS**: a fetch/parse failure for one article is recorded as
its own row (`parseStatus` in {ok,partial,failed,fetch_failed}), never
silently dropped. The notebook raises only on primary-key violations in the
tables it assembles.""")

md("## 1 — Bootstrap, freeze the culture source survey")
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

SECTION = "culture"
print("REPO_ROOT:", REPO_ROOT, "| SECTION:", SECTION)""")

code(r"""import json
from datetime import datetime, timezone

import pandas as pd
import yaml

from src.io.paths import data_dir, ensure_parent
from src.io.hashing import sha256_file
from src.io.parquet_io import write_table, read_table
from src.parsing.mbn_index_parser import INDEX_PARSER_VERSION, survey_articles_to_index_records, extract_bracket_label
from src.validation.checks import assert_primary_key, null_counts, duplicate_report

EXECUTION_TIMESTAMP = datetime.now(timezone.utc).isoformat()

CULTURE_RAW_INDEX_DIR = data_dir(REPO_ROOT, "00_raw", "mbn", "culture", "index")
CULTURE_RAW_ARTICLES_DIR = data_dir(REPO_ROOT, "00_raw", "mbn", "culture", "articles")
CULTURE_PROCESSED_DIR = data_dir(REPO_ROOT, "20_processed", "mbn", "culture")
CULTURE_INTERIM_DIR = data_dir(REPO_ROOT, "10_interim", "mbn", "culture")
CULTURE_QUALITY_DIR = data_dir(REPO_ROOT, "80_quality", "mbn", "culture")
for d in (CULTURE_RAW_INDEX_DIR, CULTURE_RAW_ARTICLES_DIR, CULTURE_PROCESSED_DIR, CULTURE_INTERIM_DIR, CULTURE_QUALITY_DIR):
    d.mkdir(parents=True, exist_ok=True)

SOURCE_SURVEY_PATH = Path("/home/sieg/projects-wsl/mbN_GUIDE_PY/crawl/mbn_culture_label_survey.json")
FROZEN_SOURCE_PATH = CULTURE_RAW_INDEX_DIR / "mbn_culture_label_survey.source.json"

import shutil
shutil.copyfile(SOURCE_SURVEY_PATH, FROZEN_SOURCE_PATH)
SOURCE_SHA256 = sha256_file(FROZEN_SOURCE_PATH)
print("frozen:", FROZEN_SOURCE_PATH.relative_to(REPO_ROOT), "sha256:", SOURCE_SHA256)

with open(FROZEN_SOURCE_PATH, encoding="utf-8") as f:
    survey = json.load(f)
print("survey totals — total_articles:", survey["total_articles"], "| labeled_count:", survey["labeled_count"])""")

md("## 2 — Build article_index (all articles, PK=articleId)")
code(r"""records = survey_articles_to_index_records(
    survey, source="mbn", section=SECTION, collected_at=EXECUTION_TIMESTAMP, raw_sha256=SOURCE_SHA256,
)
article_index = pd.DataFrame.from_records(records)
assert_primary_key(article_index, ["articleId"], context="culture article_index")
print("article_index rows:", len(article_index))

index_manifest = write_table(article_index, CULTURE_PROCESSED_DIR / "article_index", required_columns=["articleId", "rawTitle", "publishedAt"])
print("wrote:", index_manifest["parquet_path"])""")

md("## 3 — Normalize labels (extract bracket token, apply shared alias/exclusion config)")
code(r"""with open(REPO_ROOT / "config" / "label_normalization.yaml", encoding="utf-8") as f:
    LABEL_CFG = yaml.safe_load(f)
ALIASES = LABEL_CFG["aliases"]
EXCLUDED_LABELS = set(LABEL_CFG["excluded_editorial_labels"])

rows = []
for _, art in article_index.iterrows():
    raw_token = extract_bracket_label(art["rawTitle"])
    if raw_token is None:
        continue
    normalized_token = ALIASES.get(raw_token, raw_token)
    rows.append({
        "articleId": art["articleId"],
        "rawBracketToken": raw_token,
        "normalizedBracketToken": normalized_token,
        "normalizationMethod": "alias" if raw_token in ALIASES else "identity",
        "normalizationVersion": LABEL_CFG["version"],
        "isExcludedEditorialLabel": raw_token in EXCLUDED_LABELS,
        "extractionMethod": "regex_leading_bracket",
        "extractionVersion": INDEX_PARSER_VERSION,
    })
title_labels = pd.DataFrame.from_records(rows)
assert_primary_key(title_labels, ["articleId"], context="culture title_labels")

raw_freq = title_labels["rawBracketToken"].value_counts().to_dict()
normalized_freq = title_labels["normalizedBracketToken"].value_counts().to_dict()
print("title_labels rows:", len(title_labels), "| raw unique:", len(raw_freq), "| normalized unique:", len(normalized_freq))
print("excluded rows:", int(title_labels["isExcludedEditorialLabel"].sum()))

labels_manifest = write_table(title_labels, CULTURE_PROCESSED_DIR / "title_labels", required_columns=["articleId", "rawBracketToken"])
print("wrote:", labels_manifest["parquet_path"])""")

md("## 4 — Collect article bodies for the labeled, non-excluded cohort (raw-fetch is idempotent: skip if already on disk)")
code(r"""from src.collection.http_client import fetch_with_retry, attempts_to_records
from src.parsing.mbn_article_parser import (
    parse_article, result_to_body_record, result_to_block_records, result_to_author_record,
)
from src.io.hashing import sha256_file as _sha_file

cohort = title_labels[~title_labels["isExcludedEditorialLabel"]].merge(
    article_index[["articleId", "url"]], on="articleId", how="left"
)
COHORT_SIZE = len(cohort)
print("cohort size (labeled, non-excluded):", COHORT_SIZE)

body_rows, block_rows, author_rows, attempt_rows = [], [], [], []
skipped_cache_hits = 0

for i, row in enumerate(cohort.itertuples(index=False), start=1):
    html_path = CULTURE_RAW_ARTICLES_DIR / f"{row.articleId}.html"
    if html_path.exists():
        skipped_cache_hits += 1
        raw_html = html_path.read_text(encoding="utf-8")
        raw_sha256 = _sha_file(html_path)
    else:
        fetch_result = fetch_with_retry(row.url)
        attempt_rows.extend(attempts_to_records(row.articleId, fetch_result.attempts))
        if not fetch_result.ok or fetch_result.text is None:
            body_rows.append({
                "articleId": row.articleId, "rawHtmlPath": None, "rawBody": "", "cleanBody": "",
                "bodyLength": 0, "paragraphCount": 0, "language": "ko", "bodySha256": None,
                "parserVersion": None, "parseStatus": "fetch_failed", "collectedAt": EXECUTION_TIMESTAMP,
            })
            author_rows.append({
                "articleId": row.articleId, "authorRaw": None, "authorName": None, "authorEmail": None,
                "authorParseMethod": "not_found", "authorParseStatus": "not_found",
            })
            if i % 40 == 0 or i == COHORT_SIZE:
                print(f"[{i}/{COHORT_SIZE}] articleId={row.articleId} FETCH_FAILED")
            continue
        html_path.write_text(fetch_result.text, encoding="utf-8")
        raw_html = fetch_result.text
        raw_sha256 = _sha_file(html_path)

    parse_result = parse_article(raw_html)
    relative_html_path = str(html_path.relative_to(REPO_ROOT))
    body_rows.append(result_to_body_record(row.articleId, parse_result, relative_html_path, raw_sha256, EXECUTION_TIMESTAMP))
    block_rows.extend(result_to_block_records(row.articleId, parse_result))
    author_rows.append(result_to_author_record(row.articleId, parse_result))

    if i % 40 == 0 or i == COHORT_SIZE:
        print(f"[{i}/{COHORT_SIZE}] articleId={row.articleId} ok={parse_result.parseStatus} (cache_hits so far: {skipped_cache_hits})")

print("done. cache hits (skipped refetch):", skipped_cache_hits, "| newly fetched:", COHORT_SIZE - skipped_cache_hits)
print("body_rows:", len(body_rows), "block_rows:", len(block_rows), "author_rows:", len(author_rows))""")

md("## 5 — Assemble, validate PK integrity, write outputs")
code(r"""article_body = pd.DataFrame.from_records(body_rows)
article_body_block = pd.DataFrame.from_records(block_rows) if block_rows else pd.DataFrame(
    columns=["articleId", "blockIndex", "blockType", "rawText", "cleanText", "htmlFragment", "sourceSelector", "parseConfidence"]
)
article_authors = pd.DataFrame.from_records(author_rows)
fetch_attempts = pd.DataFrame.from_records(attempt_rows) if attempt_rows else pd.DataFrame(
    columns=["articleId", "attemptNumber", "url", "httpStatus", "ok", "errorType", "errorMessage", "elapsedSeconds"]
)

assert_primary_key(article_body, ["articleId"], context="culture article_body")
assert_primary_key(article_body_block, ["articleId", "blockIndex"], context="culture article_body_block")
assert_primary_key(article_authors, ["articleId"], context="culture article_authors")

parse_status_counts = article_body["parseStatus"].value_counts().to_dict()
print("parse_status_counts:", parse_status_counts)

body_manifest = write_table(article_body, CULTURE_PROCESSED_DIR / "article_body", required_columns=["articleId", "parseStatus"])
block_manifest = write_table(article_body_block, CULTURE_PROCESSED_DIR / "article_body_block", required_columns=["articleId", "blockIndex", "blockType"])
author_manifest = write_table(article_authors, CULTURE_PROCESSED_DIR / "article_authors", required_columns=["articleId"])
attempts_manifest = write_table(fetch_attempts, CULTURE_INTERIM_DIR / "fetch_attempts")

report = {
    "notebook": "02cIngestCultureCorpus.ipynb",
    "executionTimestamp": EXECUTION_TIMESTAMP,
    "cohortSize": COHORT_SIZE,
    "cacheHits": skipped_cache_hits,
    "newlyFetched": COHORT_SIZE - skipped_cache_hits,
    "parseStatusCounts": parse_status_counts,
    "rowCounts": {
        "article_index": len(article_index), "title_labels": len(title_labels),
        "article_body": len(article_body), "article_body_block": len(article_body_block),
        "article_authors": len(article_authors), "fetch_attempts": len(fetch_attempts),
    },
}
with open(CULTURE_QUALITY_DIR / "culture_corpus_ingestion_report.json", "w", encoding="utf-8") as f:
    json.dump(report, f, ensure_ascii=False, indent=2, default=str)

print(json.dumps(report, ensure_ascii=False, indent=2))""")

md("## Closing summary")
code(r"""print("=== ROW COUNTS ===")
print(report["rowCounts"])
print("=== PARSE STATUS ===")
print(parse_status_counts)
print("=== OUTPUT PATHS ===")
for m in (index_manifest, labels_manifest, body_manifest, block_manifest, author_manifest, attempts_manifest):
    print(" ", m["parquet_path"])
print("=== NEXT ===")
print("  Autonomous LLM Gold construction over a combined life+culture manifest.")""")

nb["cells"] = C
with open("notebooks/02cIngestCultureCorpus.ipynb", "w", encoding="utf-8") as f:
    nbf.write(nb, f)
print("wrote notebooks/02cIngestCultureCorpus.ipynb with", len(C), "cells")
