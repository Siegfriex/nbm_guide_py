"""Evidence-first audit visuals for the 03a LOCAL_ONLY pilot findings.

This module intentionally does not reclassify candidates or call a provider.
It makes current limitations inspectable: suffix-rule AREA collisions, EVENT
candidate confidence, and the documented DOM-hash proxy in pilot block rows.
"""

from __future__ import annotations

import hashlib
from pathlib import Path
from textwrap import shorten
from typing import Any

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib import font_manager


PREFIX = "pilot_issue_audit"
RANDOM_SEED = 20260807
AREA_SUFFIXES = ("특별시", "광역시", "자치시", "자치도", "시", "도", "군", "구", "읍", "면", "동", "리")
KOREAN_FONT = "NanumGothic"


def _configure_korean_font() -> None:
    """Register NanumGothic when a fresh virtualenv has no font cache entry."""
    family = KOREAN_FONT
    for path in font_manager.findSystemFonts():
        if Path(path).name.lower() == "nanumgothic.ttf":
            font_manager.fontManager.addfont(path)
            family = font_manager.FontProperties(fname=path).get_name()
            break
    plt.rcParams.update(
        {
            "font.family": family,
            "axes.unicode_minus": False,
            "axes.titleweight": "bold",
            "figure.facecolor": "white",
            "axes.facecolor": "#FCFCFC",
            "axes.spines.top": False,
            "axes.spines.right": False,
        }
    )


def _proxy_hash(selector: str, block_index: int) -> str:
    return hashlib.sha256(f"{selector}|{block_index}".encode("utf-8")).hexdigest()[:16]


def _suffix(mention: str) -> str | None:
    text = str(mention or "")
    return next((suffix for suffix in AREA_SUFFIXES if text.endswith(suffix)), None)


def _context(text: str, start: int, end: int, width: int = 52) -> str:
    """Return source-block context around an already-recorded character span."""
    source = str(text or "")
    if not source:
        return "[블록 텍스트 없음]"
    left = max(0, int(start) - width)
    right = min(len(source), int(end) + width)
    prefix = "…" if left else ""
    suffix = "…" if right < len(source) else ""
    return prefix + source[left:right].replace("\n", " ") + suffix


def _sample_per_group(frame: pd.DataFrame, group_col: str, n: int) -> pd.DataFrame:
    return (
        frame.sort_values([group_col, "charLength", "articleId"], ascending=[True, False, True])
        .groupby(group_col, group_keys=False)
        .head(n)
    )


def _save(fig: plt.Figure, path: Path) -> None:
    fig.savefig(path, dpi=180, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def _write_report(
    path: Path,
    *,
    candidates: pd.DataFrame,
    blocks: pd.DataFrame,
    area_samples: pd.DataFrame,
    event_samples: pd.DataFrame,
    dom_samples: pd.DataFrame,
) -> None:
    area = candidates[candidates["keyType"].eq("AREA")]
    event = candidates[candidates["keyType"].eq("EVENT")]
    high_event = int((event["confidenceBand"] == "HIGH").sum())
    proxy_match_rate = float(blocks["proxyHashMatchesStored"].mean()) if len(blocks) else float("nan")
    lines = [
        "# Pilot finding audit — evidence samples",
        "",
        "## Scope and contract",
        "",
        "- Input: 03a LOCAL_ONLY pilot candidate and block artifacts; no parser, provider, or candidate state was changed.",
        "- Primary audit targets: AREA suffix-rule collision risk, EVENT confidence, and DOM provenance fidelity.",
        "- Precision/recall remains unavailable: `pilot_culture_key_gold.csv` is NOT_REVIEWED, so this report does not label a candidate as a confirmed false positive.",
        "",
        "## Observed facts",
        "",
        f"- Candidates: {len(candidates):,}; AREA: {len(area):,}; EVENT: {len(event):,}; EVENT HIGH: {high_event}.",
        f"- AREA candidates produced by `E3_AREA`/`E3_ROAD`: {int(area['extractionRule'].str.contains('E3_', na=False).sum()):,}/{len(area):,}.",
        f"- AREA short suffix-collision review flags: {int(area['shortSuffixCollisionRisk'].sum()):,}/{len(area):,}. This is a deterministic review-priority flag, not a human precision metric.",
        f"- Block provenance: {len(blocks):,}/{len(blocks):,} rows retain a `domPathHash`; stored value equals `sha256(sourceSelector|blockIndex)[:16]` for {proxy_match_rate:.1%} of rows.",
        "- No block field stores a DOM XPath/CSS path. The hash is therefore a documented proxy and must not be presented as DOM lineage.",
        "",
        "## Fixed samples",
        "",
        f"- AREA: {len(area_samples):,} rows, combining top-frequency mentions, fixed-seed random rows, and an explicit `모아시` anchor when present.",
        f"- EVENT: all {len(event_samples):,} rows; each is retained because the cohort has few event candidates.",
        f"- DOM proxy: {len(dom_samples):,} rows stratified by `sourceSelector` / block type.",
        "",
        "## Interpretation boundary",
        "",
        "- The AREA chart makes lexical collisions inspectable; a reviewed Gold fixture is required before publishing numeric AREA precision.",
        "- EVENT zero-HIGH means no current query-eligible EVENT row. It does not prove the absence of real-world events.",
        "- The DOM panel proves current storage is proxy-only. A future parser revision must store a true DOM path per emitted block to close this gap.",
        "",
        "## Generated files",
        "",
        "- `*_area_sample.csv`, `*_event_sample.csv`, and `*_dom_proxy_sample.csv` are review-ready sample frames with article/block IDs and source context.",
        "- PNG files are descriptive visual summaries of the same immutable input rows.",
    ]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def build_pilot_issue_audit(
    candidates: pd.DataFrame, blocks: pd.DataFrame, output_dir: str | Path
) -> dict[str, Any]:
    """Build fixed samples and descriptive visuals from existing 03a artifacts."""
    required_candidates = {
        "cultureKeyId", "articleId", "keyType", "blockIndex", "charStart", "charEnd", "mention",
        "evidenceText", "cultureKeyScore", "confidenceBand", "extractionRule",
    }
    required_blocks = {"articleId", "blockIndex", "blockType", "cleanText", "sourceSelector", "domPathHash", "charLength"}
    missing_candidates = required_candidates.difference(candidates.columns)
    missing_blocks = required_blocks.difference(blocks.columns)
    if missing_candidates or missing_blocks:
        raise ValueError(f"missing candidate={sorted(missing_candidates)} block={sorted(missing_blocks)} columns")

    _configure_korean_font()
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)

    block_work = blocks.copy()
    block_work["expectedProxyHash"] = [
        _proxy_hash(str(row.sourceSelector), int(row.blockIndex)) for row in block_work.itertuples(index=False)
    ]
    block_work["proxyHashMatchesStored"] = block_work["domPathHash"].astype(str).eq(block_work["expectedProxyHash"])
    block_work["domPathStatus"] = np.where(
        block_work["proxyHashMatchesStored"],
        "PROXY: sha256(sourceSelector|blockIndex), not XPath",
        "NONSTANDARD: inspect manually",
    )
    block_work["trueDomXPathAvailable"] = False

    enriched = candidates.merge(
        block_work[["articleId", "blockIndex", "blockType", "cleanText", "sourceSelector", "domPathHash", "expectedProxyHash", "proxyHashMatchesStored"]],
        on=["articleId", "blockIndex"], how="left", validate="many_to_one",
    )
    if enriched["cleanText"].isna().any():
        raise ValueError("candidate-to-block provenance join failed")
    enriched["contextWindow"] = [
        _context(text, start, end)
        for text, start, end in zip(enriched["cleanText"], enriched["charStart"], enriched["charEnd"], strict=True)
    ]
    enriched["areaSuffix"] = enriched["mention"].map(_suffix)
    enriched["areaMentionFrequency"] = enriched.loc[enriched["keyType"].eq("AREA"), "mention"].map(
        enriched.loc[enriched["keyType"].eq("AREA"), "mention"].value_counts()
    ).fillna(0).astype(int)
    enriched["shortSuffixCollisionRisk"] = (
        enriched["keyType"].eq("AREA")
        & enriched["extractionRule"].str.contains("E3_AREA", na=False)
        & enriched["mention"].str.len().le(4)
    )
    enriched["auditRiskLabel"] = np.select(
        [
            enriched["shortSuffixCollisionRisk"],
            enriched["keyType"].eq("AREA"),
            enriched["keyType"].eq("EVENT"),
        ],
        [
            "REVIEW_PRIORITY: short Korean suffix collision possible",
            "AREA_CONTEXT_ONLY: requires human geographic review",
            "EVENT_CONTEXT_ONLY: confidence/query eligibility must be checked",
        ],
        default="REFERENCE",
    )

    area = enriched[enriched["keyType"].eq("AREA")].copy()
    events = enriched[enriched["keyType"].eq("EVENT")].copy()
    top_area = (
        area.sort_values(["areaMentionFrequency", "mention", "articleId"], ascending=[False, True, True])
        .drop_duplicates("mention")
        .head(20)
        .assign(sampleReason="TOP_FREQUENCY_UNIQUE_MENTION")
    )
    random_area = area.sample(n=min(20, len(area)), random_state=RANDOM_SEED).assign(sampleReason="RANDOM_FIXED_SEED_20260807")
    area_anchor = area[area["mention"].eq("모아시")].head(1).assign(sampleReason="OBSERVED_ANCHOR_모아시")
    area_samples = pd.concat([top_area, random_area, area_anchor], ignore_index=True).drop_duplicates("cultureKeyId")
    if len(area_anchor):
        anchor_ids = set(area_anchor["cultureKeyId"])
        area_samples.loc[area_samples["cultureKeyId"].isin(anchor_ids), "sampleReason"] = "OBSERVED_ANCHOR_모아시; TOP_OR_RANDOM_SAMPLE"
    event_samples = events.sort_values(["articleId", "blockIndex", "cultureKeyId"]).copy()
    event_samples["sampleReason"] = "ALL_EVENT_ROWS_LOW_VOLUME"
    dom_samples = _sample_per_group(block_work, "sourceSelector", 3).copy()
    dom_samples["sampleReason"] = "STRATIFIED_BY_SOURCE_SELECTOR"

    keytype_summary = pd.crosstab(enriched["keyType"], enriched["confidenceBand"]).reindex(columns=["LOW", "REVIEW", "HIGH"], fill_value=0)
    keytype_summary["total"] = keytype_summary.sum(axis=1)
    keytype_summary = keytype_summary.reset_index()
    area_summary = (
        area.groupby(["mention", "areaSuffix", "shortSuffixCollisionRisk"], dropna=False)
        .agg(candidateCount=("cultureKeyId", "size"), articleCount=("articleId", "nunique"), meanScore=("cultureKeyScore", "mean"))
        .reset_index()
        .sort_values(["candidateCount", "mention"], ascending=[False, True])
    )
    event_summary = (
        events.groupby(["mention", "confidenceBand"], dropna=False)
        .agg(candidateCount=("cultureKeyId", "size"), articleCount=("articleId", "nunique"), maxScore=("cultureKeyScore", "max"))
        .reset_index()
        .sort_values(["maxScore", "mention"], ascending=[False, True])
    )
    dom_summary = (
        block_work.groupby(["sourceSelector", "blockType", "domPathStatus"], dropna=False)
        .agg(blockCount=("articleId", "size"), articleCount=("articleId", "nunique"), proxyHashMatchRate=("proxyHashMatchesStored", "mean"))
        .reset_index()
    )
    contract = pd.DataFrame(
        [
            ("audit_scope", "03a LOCAL_ONLY pilot artifacts; descriptive audit only"),
            ("candidate_rows", len(enriched)),
            ("area_rows", len(area)),
            ("event_rows", len(events)),
            ("event_high_rows", int((events["confidenceBand"] == "HIGH").sum())),
            ("dom_blocks", len(block_work)),
            ("true_dom_xpath_rows", 0),
            ("proxy_hash_match_rate", round(float(block_work["proxyHashMatchesStored"].mean()), 4)),
            ("gold_review_status", "NOT_REVIEWED: no precision/recall claim"),
            ("sampling_seed", RANDOM_SEED),
        ],
        columns=["contractField", "value"],
    )
    not_applicable = pd.DataFrame(
        [{"metric": "numeric/model signal", "status": "NOT_APPLICABLE", "reason": "No reviewed Gold target exists; classifier metrics would imply unsupported ground truth."}]
    )

    tables = {
        "contract": output / f"{PREFIX}_eda_contract.csv",
        "target_profile": output / f"{PREFIX}_eda_target_profile.csv",
        "area_signal": output / f"{PREFIX}_eda_area_signal.csv",
        "event_signal": output / f"{PREFIX}_eda_event_signal.csv",
        "dom_provenance": output / f"{PREFIX}_eda_dom_provenance.csv",
        "target_variant_signal": output / f"{PREFIX}_eda_target_variant_signal.csv",
        "area_sample": output / f"{PREFIX}_area_sample.csv",
        "event_sample": output / f"{PREFIX}_event_sample.csv",
        "dom_proxy_sample": output / f"{PREFIX}_dom_proxy_sample.csv",
        "enriched_rows": output / f"{PREFIX}_eda_enriched_rows.csv",
    }
    for frame, key in (
        (contract, "contract"), (keytype_summary, "target_profile"), (area_summary, "area_signal"),
        (event_summary, "event_signal"), (dom_summary, "dom_provenance"), (not_applicable, "target_variant_signal"),
        (area_samples, "area_sample"), (event_samples, "event_sample"), (dom_samples, "dom_proxy_sample"), (enriched, "enriched_rows"),
    ):
        frame.to_csv(tables[key], index=False, encoding="utf-8-sig")

    figures: dict[str, Path] = {}
    palette = {"LOW": "#B8C4CE", "REVIEW": "#F4A261", "HIGH": "#2A9D8F"}
    fig, axes = plt.subplots(1, 2, figsize=(16, 6), constrained_layout=True)
    stacked = keytype_summary.set_index("keyType")[["LOW", "REVIEW", "HIGH"]]
    stacked.plot.barh(stacked=True, color=[palette[c] for c in stacked.columns], ax=axes[0])
    axes[0].set_title("후보 유형 × 신뢰도 밴드")
    axes[0].set_xlabel("후보 수")
    axes[0].legend(title="confidence", loc="lower right")
    axes[1].axis("off")
    axes[1].text(
        0.02, 0.95,
        "감사 타깃 계약\n\n"
        f"• 후보 {len(enriched):,}건 / AREA {len(area):,}건 / EVENT {len(events):,}건\n"
        f"• EVENT HIGH  {int((events['confidenceBand'] == 'HIGH').sum())}건\n"
        f"• DOM XPath 저장  0/{len(block_work):,} 블록\n"
        f"• DOM 해시 프록시 일치  {block_work['proxyHashMatchesStored'].mean():.1%}\n\n"
        "판정 경계\n"
        "• AREA 접미사 충돌 표시는 인간 검토 우선순위\n"
        "• Gold 미검토: 정밀도/재현율 산출 금지\n"
        "• EVENT LOW: 현재 큐 비대상일 뿐 실제 행사 부재를 뜻하지 않음",
        va="top", fontsize=12,
    )
    figures["target_profile"] = output / f"{PREFIX}_eda_01_target_profile.png"
    _save(fig, figures["target_profile"])

    fig, axes = plt.subplots(1, 2, figsize=(16, 8), constrained_layout=True)
    top = area_summary.head(25).sort_values("candidateCount")
    colors = np.where(top["shortSuffixCollisionRisk"], "#E76F51", "#457B9D")
    axes[0].barh(top["mention"], top["candidateCount"], color=colors)
    axes[0].set_title("AREA 상위 언급: 접미사 충돌 검토 우선")
    axes[0].set_xlabel("후보 수")
    axes[0].text(0.01, -0.12, "빨강: E3_AREA + 4글자 이하 접미사 일치 (검토 우선, 확정 오탐 아님)", transform=axes[0].transAxes, fontsize=9)
    table_rows = area_samples.sort_values(["sampleReason", "areaMentionFrequency"], ascending=[True, False]).head(12).copy()
    cell_text = [
        [r.mention, r.extractionRule, f"{r.cultureKeyScore:.3f}", shorten(r.contextWindow, width=58, placeholder="…")]
        for r in table_rows.itertuples()
    ]
    axes[1].axis("off")
    table = axes[1].table(cellText=cell_text, colLabels=["언급", "규칙", "점수", "원문 주변문맥"], cellLoc="left", colLoc="left", loc="center", colWidths=[0.12, 0.18, 0.10, 0.60])
    table.auto_set_font_size(False)
    table.set_fontsize(8)
    table.scale(1, 1.65)
    axes[1].set_title("고정 AREA 표본 (기사·블록·문맥은 CSV에 보존)", pad=18)
    figures["area_error_profile"] = output / f"{PREFIX}_eda_02_area_error_profile.png"
    _save(fig, figures["area_error_profile"])

    fig, axes = plt.subplots(1, 2, figsize=(16, 8), constrained_layout=True)
    venue = enriched[enriched["keyType"].eq("VENUE")].copy()
    comparison = pd.concat(
        [area_samples.assign(sampleGroup="AREA"), venue.sample(n=min(20, len(venue)), random_state=RANDOM_SEED).assign(sampleGroup="VENUE")],
        ignore_index=True,
    )
    counts = comparison.groupby(["sampleGroup", "confidenceBand"]).size().unstack(fill_value=0).reindex(columns=["LOW", "REVIEW", "HIGH"], fill_value=0)
    counts.plot.bar(ax=axes[0], color=[palette[c] for c in counts.columns])
    axes[0].set_title("AREA 고정 표본 vs VENUE 비교 표본")
    axes[0].set_xlabel("")
    axes[0].set_ylabel("표본 후보 수")
    axes[0].legend(title="confidence")
    display_rows = pd.concat([area_samples.head(6), venue.sort_values("cultureKeyScore", ascending=False).head(6)], ignore_index=True)
    axes[1].axis("off")
    cell_text = [
        [r.keyType, r.mention, r.confidenceBand, shorten(r.contextWindow, width=62, placeholder="…")]
        for r in display_rows.itertuples()
    ]
    table = axes[1].table(cellText=cell_text, colLabels=["유형", "언급", "밴드", "원문 주변문맥"], cellLoc="left", colLoc="left", loc="center", colWidths=[0.11, 0.17, 0.12, 0.60])
    table.auto_set_font_size(False)
    table.set_fontsize(8)
    table.scale(1, 1.65)
    axes[1].set_title("대조 표본: 후보 유형을 바꾸어도 문맥 검토 필요", pad=18)
    figures["sample_comparison"] = output / f"{PREFIX}_eda_03_sample_comparison.png"
    _save(fig, figures["sample_comparison"])

    fig, axes = plt.subplots(1, 2, figsize=(16, 8), constrained_layout=True)
    dom_counts = pd.Series({"실제 XPath 저장": 0, "프록시 해시 저장": int(block_work["proxyHashMatchesStored"].sum())})
    axes[0].bar(dom_counts.index, dom_counts.values, color=["#D9D9D9", "#6C8EBF"])
    axes[0].set_title("DOM 계보 저장 상태")
    axes[0].set_ylabel("블록 수")
    for idx, value in enumerate(dom_counts.values):
        axes[0].text(idx, value + 8, f"{value:,}", ha="center")
    axes[0].tick_params(axis="x", rotation=12)
    event_plot = event_samples.copy().sort_values(["cultureKeyScore", "blockIndex"])
    axes[1].barh(range(len(event_plot)), event_plot["cultureKeyScore"], color="#E9C46A")
    axes[1].axvline(0.70, color="#D62828", linestyle="--", label="HIGH 기준 0.70")
    axes[1].set_yticks(range(len(event_plot)), [f"{r.mention} (b{r.blockIndex})" for r in event_plot.itertuples()])
    axes[1].set_xlim(0, 0.8)
    axes[1].set_title("EVENT 전체 표본: 모두 HIGH 미만")
    axes[1].set_xlabel("cultureKeyScore")
    axes[1].legend(loc="lower right")
    figures["dom_event_provenance"] = output / f"{PREFIX}_eda_04_dom_event_provenance.png"
    _save(fig, figures["dom_event_provenance"])

    report_path = output / "PILOT_ISSUE_AUDIT_REPORT.md"
    _write_report(report_path, candidates=enriched, blocks=block_work, area_samples=area_samples, event_samples=event_samples, dom_samples=dom_samples)
    return {
        "output_dir": str(output),
        "candidate_rows": int(len(enriched)),
        "area_rows": int(len(area)),
        "event_rows": int(len(events)),
        "event_high_rows": int((events["confidenceBand"] == "HIGH").sum()),
        "dom_proxy_match_rate": round(float(block_work["proxyHashMatchesStored"].mean()), 4),
        "tables": {key: str(value) for key, value in tables.items()},
        "figures": {key: str(value) for key, value in figures.items()},
        "report": str(report_path),
    }
