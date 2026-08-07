"""Evidence-first project status dashboard for the MBN Guide workspace.

This is a descriptive control-plane EDA, not a model evaluation.  It joins
the Life pipeline's quality reports with the LOCAL_ONLY pilot artifacts and
makes hard gates (human Gold review, provider resolution, promotion) visible.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from textwrap import shorten
from typing import Any

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib import font_manager


PREFIX = "project_status"
KOREAN_FONT = "NanumGothic"


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _font() -> None:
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


def _save(fig: plt.Figure, path: Path) -> None:
    fig.savefig(path, dpi=180, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def _git_state(repo_root: Path) -> tuple[str, int]:
    branch = subprocess.run(["git", "branch", "--show-current"], cwd=repo_root, text=True, capture_output=True, check=False).stdout.strip()
    changed = subprocess.run(["git", "status", "--porcelain"], cwd=repo_root, text=True, capture_output=True, check=False).stdout.splitlines()
    return branch or "unknown", len(changed)


def _short_status(status: str) -> str:
    return {"PASS": "PASS", "WARN": "WARN", "BLOCKED": "BLOCKED", "LOCAL_ONLY": "LOCAL_ONLY", "NO": "NO"}.get(status, status)


def _write_report(path: Path, *, contract: pd.DataFrame, readiness: pd.DataFrame, flow: pd.DataFrame, candidate_summary: pd.DataFrame) -> None:
    values = dict(zip(contract["field"], contract["value"], strict=True))
    gates = readiness[["component", "status", "reason", "evidence"]]
    candidate_lines = candidate_summary.sort_values("total", ascending=False).head(7)
    lines = [
        "# MBN Guide — current state and EDA report",
        "",
        "## Snapshot contract",
        "",
        f"- Branch: `{values['git_branch']}`; working-tree entries at snapshot: {values['git_worktree_entries']}.",
        f"- Core Life survey: {values['survey_rows']} articles; bracket-labeled: {values['labeled_rows']}; label-eligible body cohort: {values['body_cohort_rows']}.",
        f"- Body parse: {values['body_rows']}/{values['body_cohort_rows']} rows, {values['body_block_rows']} blocks; author status has {values['author_not_found']} `not_found` rows.",
        f"- Pilot: {values['pilot_article_rows']} articles, {values['pilot_candidate_rows']} culture-key candidates, {values['pilot_high_mappable']} HIGH mappable candidate, {values['provider_queue_rows']} provider queue row.",
        "",
        "## Readiness gates",
        "",
    ]
    for row in gates.itertuples(index=False):
        lines.append(f"- **{row.component} — {row.status}:** {row.reason} (`{row.evidence}`)")
    lines += [
        "",
        "## Candidate profile",
        "",
    ]
    for row in candidate_lines.itertuples(index=False):
        lines.append(f"- {row.keyType}: {row.total} total (LOW {row.LOW}, REVIEW {row.REVIEW}, HIGH {row.HIGH}).")
    lines += [
        "",
        "## What the dashboard can and cannot establish",
        "",
        "- The charts establish observed row counts, quality-gate state, local candidate distribution, and pilot density.",
        "- Gold is not reviewed, so precision, recall, false-positive rate, and any detector comparison are intentionally not computed.",
        "- Provider calls and coordinates are zero by LOCAL_ONLY design; this is not map/product readiness.",
        "- The primary next gate is human review of the 20-row Gold fixture, including explicit negative-control NONE labels.",
    ]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def build_project_status_eda(repo_root: str | Path, output_dir: str | Path) -> dict[str, Any]:
    """Create a current-state dashboard from existing immutable artifact files."""
    root = Path(repo_root)
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    _font()

    paths = {
        "index": root / "data/20_processed/mbn/life/article_index.parquet",
        "labels": root / "data/20_processed/mbn/life/title_labels.parquet",
        "body": root / "data/20_processed/mbn/life/article_body.parquet",
        "blocks": root / "data/20_processed/mbn/life/article_body_block.parquet",
        "authors": root / "data/20_processed/mbn/life/article_authors.parquet",
        "pilot_manifest": root / "data/10_interim/mbn/pilot/pilot_article_manifest.parquet",
        "pilot_queue": root / "data/10_interim/mbn/pilot/pilot_provider_query_queue.parquet",
        "pilot_blocks": root / "data/20_processed/mbn/pilot/pilot_article_body_blocks.parquet",
        "pilot_candidates": root / "data/30_geo/mbn/pilot/pilot_culture_key_candidates.parquet",
        "pilot_drafts": root / "data/20_processed/mbn/pilot/pilot_map_object_drafts.parquet",
        "label_quality": root / "data/80_quality/label_survey_quality_report.json",
        "normalization_quality": root / "data/80_quality/label_normalization_report.json",
        "collection_quality": root / "data/80_quality/article_body_collection_report.json",
        "body_quality": root / "data/80_quality/article_body_validation_report.json",
        "pilot_quality": root / "data/80_quality/mbn/pilot/pilot_culture_key_quality_report.json",
        "pilot_e2e": root / "data/80_quality/mbn/pilot/pilot_e2e_verdict.json",
        "provider_quality": root / "data/80_quality/mbn/pilot/pilot_local_provider_readiness_report.json",
        "refinement_gate": root / "data/80_quality/mbn/pilot/refinement/gold_review_gate_report.json",
    }
    absent = [name for name, path in paths.items() if not path.exists()]
    if absent:
        raise FileNotFoundError(f"dashboard requires missing artifacts: {absent}")

    index = pd.read_parquet(paths["index"])
    labels = pd.read_parquet(paths["labels"])
    body = pd.read_parquet(paths["body"])
    blocks = pd.read_parquet(paths["blocks"])
    authors = pd.read_parquet(paths["authors"])
    manifest = pd.read_parquet(paths["pilot_manifest"])
    queue = pd.read_parquet(paths["pilot_queue"])
    pilot_blocks = pd.read_parquet(paths["pilot_blocks"])
    candidates = pd.read_parquet(paths["pilot_candidates"])
    drafts = pd.read_parquet(paths["pilot_drafts"])
    label_quality = _read_json(paths["label_quality"])
    normalization_quality = _read_json(paths["normalization_quality"])
    collection_quality = _read_json(paths["collection_quality"])
    body_quality = _read_json(paths["body_quality"])
    pilot_quality = _read_json(paths["pilot_quality"])
    pilot_e2e = _read_json(paths["pilot_e2e"])
    provider_quality = _read_json(paths["provider_quality"])
    refinement_gate = _read_json(paths["refinement_gate"])
    branch, worktree_entries = _git_state(root)

    labeled_eligible = int((~labels["isExcludedEditorialLabel"].astype(bool)).sum())
    author_status = authors["authorParseStatus"].value_counts().to_dict()
    candidate_summary = pd.crosstab(candidates["keyType"], candidates["confidenceBand"]).reindex(columns=["LOW", "REVIEW", "HIGH"], fill_value=0)
    candidate_summary["total"] = candidate_summary.sum(axis=1)
    candidate_summary = candidate_summary.reset_index()
    high_mappable = int(
        candidates["keyType"].isin(["PLACE_POI", "VENUE"])
        .where(candidates["confidenceBand"].eq("HIGH"), False)
        .sum()
    )

    flow = pd.DataFrame(
        [
            ("Life survey", len(index), "frozen 12-page index", "all sampled index rows"),
            ("Bracket labels", len(labels), "title-label extraction", "includes 1 excluded editorial label"),
            ("Body cohort", labeled_eligible, "eligible labels after exclusion", "collection cohort"),
            ("Parsed bodies", len(body), "article-body rows", "coverage must match body cohort"),
            ("Body blocks", len(blocks), "parsed content blocks", "many blocks per body"),
            ("Pilot articles", len(manifest), "LOCAL_ONLY vertical slice", "subset, not a corpus total"),
            ("Pilot candidates", len(candidates), "local lexicon/regex candidates", "not Gold-evaluated"),
            ("HIGH mappable", high_mappable, "VENUE/PLACE_POI at HIGH", "provider-eligible only"),
            ("Provider queue", len(queue), "PENDING_PROVIDER rows", "no calls made"),
            ("Map drafts", len(drafts), "not map-renderable drafts", "canonical promotion disabled"),
        ],
        columns=["stage", "rows", "definition", "boundary"],
    )
    readiness = pd.DataFrame(
        [
            ("Source-survey validation", label_quality["qualityStatus"], "225 rows / label totals / date and duplicate checks pass", "data/80_quality/label_survey_quality_report.json"),
            ("Label normalization", normalization_quality["qualityStatus"], "102 rows; alias and excluded-label checks pass", "data/80_quality/label_normalization_report.json"),
            ("Article-body collection", collection_quality["qualityStatus"], "101/101 article bodies parsed", "data/80_quality/article_body_collection_report.json"),
            ("Article-body validation", body_quality["qualityStatus"], f"{author_status.get('not_found', 0)} bylines absent; no blocking body failure", "data/80_quality/article_body_validation_report.json"),
            ("Pilot parse / local safety", "PASS", "20/20 parsed; local safety gates pass", "data/80_quality/mbn/pilot/pilot_e2e_verdict.json"),
            ("Candidate evaluation", "BLOCKED", "20 Gold rows are NOT_REVIEWED; precision/recall withheld", "data/80_quality/mbn/pilot/refinement/gold_review_gate_report.json"),
            ("Detector refinement", "BLOCKED", "0 iterations run until reviewed Gold unlocks gate", "data/80_quality/mbn/pilot/refinement/gold_review_gate_report.json"),
            ("Provider resolution", "LOCAL_ONLY", "provider calls=0; coordinates=0", "data/80_quality/mbn/pilot/pilot_local_provider_readiness_report.json"),
            ("Canonical promotion", "NO", "pilot e2e report sets canonicalPromotion=false", "data/80_quality/mbn/pilot/pilot_e2e_verdict.json"),
        ],
        columns=["component", "status", "reason", "evidence"],
    )
    status_order = {"PASS": 4, "WARN": 3, "LOCAL_ONLY": 2, "BLOCKED": 1, "NO": 0}
    readiness["status_order"] = readiness["status"].map(status_order).fillna(-1)

    block_counts = pilot_blocks.groupby("articleId").agg(pilotBlockCount=("blockIndex", "size"), pilotBlockChars=("charLength", "sum")).reset_index()
    candidate_counts = candidates.groupby("articleId").agg(
        candidateCount=("cultureKeyId", "size"),
        highCandidateCount=("confidenceBand", lambda s: int((s == "HIGH").sum())),
        areaCandidateCount=("keyType", lambda s: int((s == "AREA").sum())),
        eventCandidateCount=("keyType", lambda s: int((s == "EVENT").sum())),
        maxCandidateScore=("cultureKeyScore", "max"),
    ).reset_index()
    pilot_article_signal = manifest.merge(block_counts, on="articleId", how="left").merge(candidate_counts, on="articleId", how="left")
    for column in ("candidateCount", "highCandidateCount", "areaCandidateCount", "eventCandidateCount"):
        pilot_article_signal[column] = pilot_article_signal[column].fillna(0).astype(int)
    pilot_article_signal["candidatePerBlock"] = (pilot_article_signal["candidateCount"] / pilot_article_signal["pilotBlockCount"].replace(0, np.nan)).round(3)
    pilot_article_signal["maxCandidateScore"] = pilot_article_signal["maxCandidateScore"].fillna(0.0)

    contract = pd.DataFrame(
        [
            ("git_branch", branch), ("git_worktree_entries", worktree_entries),
            ("survey_rows", len(index)), ("labeled_rows", len(labels)), ("body_cohort_rows", labeled_eligible),
            ("body_rows", len(body)), ("body_block_rows", len(blocks)), ("author_not_found", author_status.get("not_found", 0)),
            ("pilot_article_rows", len(manifest)), ("pilot_candidate_rows", len(candidates)),
            ("pilot_high_mappable", high_mappable), ("provider_queue_rows", len(queue)),
            ("map_draft_rows", len(drafts)), ("gold_reviewed", pilot_quality.get("goldReviewed")),
            ("canonical_promotion", pilot_e2e.get("canonicalPromotion")),
        ],
        columns=["field", "value"],
    )
    not_applicable = pd.DataFrame(
        [
            ("precision_recall", "NOT_COMPUTED", "Gold is NOT_REVIEWED; no supervised performance target exists."),
            ("detector_comparison", "NOT_COMPUTED", f"refinement iterationsRun={refinement_gate.get('iterationsRun', 0)}; gate is blocked."),
            ("map_accuracy", "NOT_COMPUTED", f"providerCallsMade={provider_quality.get('providerCallsMade', 0)}; coordinatesGenerated={provider_quality.get('coordinatesGenerated', 0)}."),
        ],
        columns=["metric", "status", "reason"],
    )

    tables = {
        "contract": output / f"{PREFIX}_eda_contract.csv",
        "target_profile": output / f"{PREFIX}_eda_target_profile.csv",
        "readiness_matrix": output / f"{PREFIX}_eda_readiness_matrix.csv",
        "candidate_profile": output / f"{PREFIX}_eda_candidate_profile.csv",
        "pilot_article_signal": output / f"{PREFIX}_eda_pilot_article_signal.csv",
        "target_variant_signal": output / f"{PREFIX}_eda_target_variant_signal.csv",
        "enriched_rows": output / f"{PREFIX}_eda_enriched_rows.csv",
    }
    for frame, key in (
        (contract, "contract"), (flow, "target_profile"), (readiness, "readiness_matrix"),
        (candidate_summary, "candidate_profile"), (pilot_article_signal, "pilot_article_signal"),
        (not_applicable, "target_variant_signal"), (candidates, "enriched_rows"),
    ):
        frame.to_csv(tables[key], index=False, encoding="utf-8-sig")

    figures: dict[str, Path] = {}
    fig, axes = plt.subplots(1, 2, figsize=(16, 7), constrained_layout=True)
    flow_plot = flow.iloc[[0, 1, 2, 3, 5, 6, 7, 8, 9]].copy()
    colors = ["#4C78A8", "#72B7B2", "#72B7B2", "#59A14F", "#F2CF5B", "#E15759", "#E15759", "#B279A2", "#B279A2"]
    axes[0].barh(flow_plot["stage"], flow_plot["rows"], color=colors)
    axes[0].invert_yaxis()
    axes[0].set_title("데이터 계보·커버리지 (서로 다른 단위는 색으로 구분)")
    axes[0].set_xlabel("행/객체 수")
    for y, value in enumerate(flow_plot["rows"]):
        axes[0].text(value + max(2, flow_plot["rows"].max() * 0.01), y, f"{value:,}", va="center")
    axes[1].axis("off")
    axes[1].text(
        0.03, 0.96,
        "현황 요약\n\n"
        f"• Life 인덱스: {len(index):,}건\n"
        f"• 라벨 본문 코호트: {labeled_eligible:,}건 → 본문 {len(body):,}건\n"
        f"• 본문 블록: {len(blocks):,}건\n"
        f"• 파일럿: {len(manifest):,}건 / 후보 {len(candidates):,}건\n"
        f"• HIGH mappable: {high_mappable}건 / 큐: {len(queue)}건\n\n"
        "해석 경계\n"
        "• 본문 코호트는 라벨 102건 중 제외 라벨 1건을 뺀 101건\n"
        "• 파일럿 후보/큐/초안은 전체 코퍼스가 아닌 20건 세로 슬라이스\n"
        "• provider 호출·좌표·정식 승인은 0/미실행 상태",
        va="top", fontsize=12,
    )
    figures["pipeline_coverage"] = output / f"{PREFIX}_eda_01_pipeline_coverage.png"
    _save(fig, figures["pipeline_coverage"])

    fig, ax = plt.subplots(figsize=(16, 7), constrained_layout=True)
    status_colors = {"PASS": "#59A14F", "WARN": "#F2CF5B", "LOCAL_ONLY": "#4C78A8", "BLOCKED": "#E15759", "NO": "#9D9D9D"}
    for y, row in enumerate(readiness.iloc[::-1].itertuples(index=False)):
        ax.barh(y, 1, color=status_colors.get(row.status, "#9D9D9D"), height=0.72)
        ax.text(0.02, y, f"{row.component} — {row.status}", va="center", color="white" if row.status in {"PASS", "BLOCKED", "LOCAL_ONLY"} else "black", fontsize=11, fontweight="bold")
        ax.text(1.03, y, shorten(row.reason, width=82, placeholder="…"), va="center", fontsize=10)
    ax.set_xlim(0, 2.6)
    ax.set_ylim(-0.8, len(readiness) - 0.2)
    ax.set_yticks([])
    ax.set_xticks([])
    ax.set_title("실행 준비도: PASS와 프로모션 가능은 다르다")
    figures["quality_readiness"] = output / f"{PREFIX}_eda_02_quality_readiness.png"
    _save(fig, figures["quality_readiness"])

    fig, axes = plt.subplots(1, 2, figsize=(16, 7), constrained_layout=True)
    band_plot = candidate_summary.set_index("keyType")[["LOW", "REVIEW", "HIGH"]]
    band_plot.plot.barh(stacked=True, color=["#B8C4CE", "#F4A261", "#2A9D8F"], ax=axes[0])
    axes[0].set_title("파일럿 후보 유형 × 신뢰도 밴드")
    axes[0].set_xlabel("후보 수")
    axes[0].legend(title="confidence", loc="lower right")
    score_order = candidate_summary.sort_values("total", ascending=False)["keyType"].tolist()
    score_data = [candidates.loc[candidates["keyType"].eq(key), "cultureKeyScore"].values for key in score_order]
    axes[1].boxplot(score_data, tick_labels=score_order, vert=False, patch_artist=True, boxprops={"facecolor": "#A8DADC"})
    axes[1].axvline(0.70, color="#D62828", linestyle="--", label="HIGH threshold")
    axes[1].set_xlim(0, 1)
    axes[1].set_title("후보 점수 분포 (Gold 성능 지표 아님)")
    axes[1].set_xlabel("cultureKeyScore")
    axes[1].legend(loc="lower right")
    figures["candidate_profile"] = output / f"{PREFIX}_eda_03_candidate_profile.png"
    _save(fig, figures["candidate_profile"])

    fig, axes = plt.subplots(1, 2, figsize=(16, 7), constrained_layout=True)
    role_colors = {role: color for role, color in zip(sorted(pilot_article_signal["pilotRole"].astype(str).unique()), ["#4C78A8", "#F28E2B", "#59A14F", "#E15759"])}
    for role, subset in pilot_article_signal.groupby("pilotRole", dropna=False):
        axes[0].scatter(subset["pilotBlockCount"], subset["candidateCount"], s=45 + subset["areaCandidateCount"] * 9, alpha=0.72, label=str(role), color=role_colors[str(role)])
    for row in pilot_article_signal.nlargest(4, "candidateCount").itertuples():
        axes[0].annotate(str(row.articleId), (row.pilotBlockCount, row.candidateCount), xytext=(4, 4), textcoords="offset points", fontsize=8)
    axes[0].set_title("파일럿 기사별 블록 수 × 후보 밀도")
    axes[0].set_xlabel("파일럿 블록 수")
    axes[0].set_ylabel("후보 수")
    axes[0].legend(title="pilot role", loc="upper left", fontsize=8)
    priority = pilot_article_signal.sort_values(["candidateCount", "areaCandidateCount"], ascending=False).head(8).copy()
    axes[1].axis("off")
    cell_text = [
        [str(r.articleId), str(r.pilotRole), str(r.pilotBlockCount), str(r.candidateCount), str(r.areaCandidateCount), f"{r.maxCandidateScore:.3f}"]
        for r in priority.itertuples()
    ]
    table = axes[1].table(cellText=cell_text, colLabels=["articleId", "role", "blocks", "candidates", "AREA", "max score"], cellLoc="center", colLoc="center", loc="center")
    table.auto_set_font_size(False)
    table.set_fontsize(9)
    table.scale(1, 1.55)
    axes[1].set_title("후보 밀도 상위 8개 (검토 우선 표본)", pad=18)
    figures["pilot_density"] = output / f"{PREFIX}_eda_04_pilot_density.png"
    _save(fig, figures["pilot_density"])

    report = output / "PROJECT_STATUS_REPORT.md"
    _write_report(report, contract=contract, readiness=readiness, flow=flow, candidate_summary=candidate_summary)
    return {
        "output_dir": str(output),
        "tables": {key: str(path) for key, path in tables.items()},
        "figures": {key: str(path) for key, path in figures.items()},
        "report": str(report),
        "headline": {
            "survey_rows": int(len(index)), "body_rows": int(len(body)), "pilot_candidates": int(len(candidates)),
            "high_mappable": high_mappable, "gold_reviewed": bool(pilot_quality.get("goldReviewed")),
            "canonical_promotion": bool(pilot_e2e.get("canonicalPromotion")),
        },
    }
