"""Read-only EDA artifacts for the 03a.1 culture-key refinement iterations.

This module deliberately visualizes *observed evaluation outputs*.  The Gold
fixture is marked as AI-panel reviewed, not expert-human reviewed, and the
charts never turn the RULE_BASELINE_STOP result into a release claim.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import matplotlib
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd


RULE_LABELS = {
    "v2_baseline_replay": "v2 baseline",
    "v3_area_lexicon_span_boundary": "v3 area lexicon",
    "v4_context_gate_score_rebalance": "v4 context gate",
}
RULE_ORDER = list(RULE_LABELS)
EVENT_SUFFIXES = ("축제", "페스티벌", "박람회", "마라톤", "콘서트", "전시회", "엑스포", "페어")
METRIC_LABELS = {
    "mappableCandidatePrecision": "Mappable",
    "areaPrecision": "AREA",
    "venuePrecision": "VENUE",
    "eventPrecision": "EVENT",
}


def _configure_korean_font() -> None:
    candidates = ["NanumGothic", "Noto Sans CJK KR", "Malgun Gothic", "DejaVu Sans"]
    available = {font.name for font in matplotlib.font_manager.fontManager.ttflist}
    plt.rcParams["font.family"] = next((font for font in candidates if font in available), "DejaVu Sans")
    plt.rcParams["axes.unicode_minus"] = False


def _canon(value: object) -> str:
    return re.sub(r"[\s\(\)\[\]{}·,\.:;!?\"'‘’“”\-…]", "", str(value)).lower()


def _load_metrics(repo_root: Path) -> tuple[pd.DataFrame, dict[str, dict]]:
    root = repo_root / "data/80_quality/mbn/pilot/refinement"
    rows: list[dict] = []
    raw: dict[str, dict] = {}
    for version in RULE_ORDER:
        path = root / f"culture_key_rules_{version}" / "metrics.json"
        payload = json.loads(path.read_text(encoding="utf-8"))
        raw[version] = payload
        rows.append({"ruleVersion": version, **{key: payload.get(key) for key in (
            "candidateCount", "candidatePrecision", "candidateRecall",
            "mappableCandidatePrecision", "mappableCandidateRecall", "areaPrecision",
            "venuePrecision", "eventPrecision", "negativeControlPassRate",
            "falseMappableCandidateCount", "highConfidenceFalsePositiveCount",
            "evidenceCoverage", "spanBoundaryFailureCount",
        )}})
    return pd.DataFrame(rows), raw


def _event_diagnostic(repo_root: Path) -> pd.DataFrame:
    gold = pd.read_csv(repo_root / "data/30_geo/mbn/pilot/pilot_culture_key_gold.csv")
    gold = gold.loc[gold["expectedKeyType"].eq("EVENT")].copy()
    candidate_path = (
        repo_root / "data/30_geo/mbn/pilot/refinement/"
        "culture_key_rules_v4_context_gate_score_rebalance/culture_key_candidates.parquet"
    )
    candidates = pd.read_parquet(candidate_path)
    candidates = candidates.loc[candidates["keyType"].eq("EVENT")].copy()
    gold["articleId"] = gold["articleId"].astype(str)
    candidates["articleId"] = candidates["articleId"].astype(str)

    rows: list[dict] = []
    for row in gold.itertuples(index=False):
        same_block = candidates.loc[
            candidates["articleId"].eq(str(row.articleId))
            & candidates["blockIndex"].eq(row.expectedBlockIndex)
        ]
        mentions = same_block["mention"].astype(str).tolist()
        exact = any(_canon(value) == _canon(row.expectedMention) for value in mentions)
        if exact:
            status = "EXACT_MATCH"
            cause = "same-block canonical mention match"
        elif not mentions:
            status = "NO_EVENT_CANDIDATE_SAME_BLOCK"
            suffix_hit = any(str(row.expectedMention).replace(" ", "").endswith(suffix) for suffix in EVENT_SUFFIXES)
            cause = "pattern did not emit a same-block candidate" if suffix_hit else "event name lacks the current suffix lexicon"
        else:
            status = "SPAN_OR_NORMALIZATION_MISMATCH"
            if "&" in str(row.expectedMention):
                cause = "ampersand/space breaks the regex character class; suffix-side span emitted"
            elif any(_canon(value) in _canon(row.expectedMention) for value in mentions):
                cause = "candidate is a strict substring; year/location/season prefix was lost"
            else:
                cause = "same-block candidate differs from Gold canonical mention"
        rows.append({
            "articleId": str(row.articleId),
            "blockIndex": int(row.expectedBlockIndex),
            "goldMention": row.expectedMention,
            "candidateMentions": " | ".join(mentions) if mentions else "—",
            "diagnosticStatus": status,
            "diagnosticCause": cause,
            "goldShouldMap": bool(row.expectedShouldMap),
        })
    return pd.DataFrame(rows)


def _save_csv(df: pd.DataFrame, path: Path) -> None:
    df.to_csv(path, index=False, encoding="utf-8-sig")


def build_pilot_refinement_eda(repo_root: str | Path, output_dir: str | Path) -> dict[str, object]:
    """Create comparison CSV/PNG/report assets without rerunning any detector."""
    _configure_korean_font()
    repo = Path(repo_root)
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)

    metrics, raw_metrics = _load_metrics(repo)
    comparison = pd.read_csv(repo / "data/80_quality/mbn/pilot/refinement/iteration_comparison.csv")
    final = json.loads((repo / "data/80_quality/mbn/pilot/refinement/final_verdict.json").read_text(encoding="utf-8"))
    provenance = json.loads((repo / "data/30_geo/mbn/pilot/pilot_culture_key_gold.provenance.json").read_text(encoding="utf-8"))
    event_cases = _event_diagnostic(repo)

    contract = pd.DataFrame([
        {"field": "primary_target", "value": "mappableCandidatePrecision", "meaning": "mappable candidate exact-match precision; acceptance threshold 0.85"},
        {"field": "secondary_target", "value": "per-type precision", "meaning": "AREA/VENUE/EVENT exact-match diagnostic"},
        {"field": "evaluation_grain", "value": "articleId + keyType + canonical mention", "meaning": "set-based, not block-aligned"},
        {"field": "gold_provenance", "value": provenance["goldProvenance"], "meaning": "AI-panel review; not domain-expert human review"},
        {"field": "final_verdict", "value": final["verdict"], "meaning": final["reason"]},
    ])
    target_profile = metrics[["ruleVersion", "candidateCount", "candidatePrecision", "candidateRecall", "mappableCandidatePrecision", "mappableCandidateRecall"]].copy()
    target_profile["candidateReductionVsV2"] = 1 - target_profile["candidateCount"] / float(target_profile.iloc[0]["candidateCount"])
    type_precision = metrics.melt(id_vars=["ruleVersion"], value_vars=list(METRIC_LABELS), var_name="metric", value_name="precision")
    type_precision["metricLabel"] = type_precision["metric"].map(METRIC_LABELS)
    guardrails = metrics[["ruleVersion", "candidateCount", "falseMappableCandidateCount", "highConfidenceFalsePositiveCount", "spanBoundaryFailureCount", "negativeControlPassRate", "evidenceCoverage"]].copy()
    for version, raw in raw_metrics.items():
        counts = raw.get("counts", {}).get("perType", {})
        for key_type in ("AREA", "VENUE", "EVENT", "PLACE_POI"):
            for count_name, value in counts.get(key_type, {}).items():
                guardrails.loc[guardrails.ruleVersion.eq(version), f"{key_type}_{count_name}"] = value

    _save_csv(contract, out / "pilot_refinement_eda_contract.csv")
    _save_csv(target_profile, out / "pilot_refinement_eda_target_profile.csv")
    _save_csv(type_precision, out / "pilot_refinement_eda_target_variant_signal.csv")
    _save_csv(type_precision, out / "pilot_refinement_eda_type_precision.csv")
    _save_csv(guardrails, out / "pilot_refinement_eda_guardrails.csv")
    _save_csv(event_cases, out / "pilot_refinement_eda_event_span_cases.csv")
    _save_csv(comparison, out / "pilot_refinement_eda_iteration_comparison.csv")

    labels = [RULE_LABELS[value] for value in RULE_ORDER]
    colors = {"Mappable": "#4C78A8", "AREA": "#59A14F", "VENUE": "#F28E2B", "EVENT": "#E15759"}

    fig, ax = plt.subplots(figsize=(15, 8), constrained_layout=True)
    x = np.arange(len(RULE_ORDER))
    width = 0.18
    for index, metric in enumerate(METRIC_LABELS):
        values = [float(metrics.loc[metrics.ruleVersion.eq(version), metric].iloc[0]) for version in RULE_ORDER]
        bars = ax.bar(x + (index - 1.5) * width, values, width, label=METRIC_LABELS[metric], color=colors[METRIC_LABELS[metric]])
        for bar, value in zip(bars, values):
            ax.text(bar.get_x() + bar.get_width() / 2, value + .015, f"{value:.3f}", ha="center", va="bottom", fontsize=9)
    ax.axhline(.85, color="#C73E1D", ls="--", lw=2, label="mappable acceptance 0.85")
    ax.set_xticks(x, labels)
    ax.set_ylim(0, 1.02)
    ax.set_ylabel("Exact-match precision")
    ax.set_title("v2 → v4: precision by target type (AI-panel Gold)")
    ax.legend(ncol=5, loc="upper center", bbox_to_anchor=(.5, -0.12))
    fig.savefig(out / "pilot_refinement_eda_01_precision_by_version.png", dpi=180, bbox_inches="tight")
    plt.close(fig)

    fig, axes = plt.subplots(1, 2, figsize=(16, 7), constrained_layout=True)
    axes[0].plot(labels, metrics["candidateCount"], marker="o", ms=9, lw=3, color="#4C78A8")
    for label, value in zip(labels, metrics["candidateCount"]):
        axes[0].annotate(f"{int(value)}", (label, value), xytext=(0, 10), textcoords="offset points", ha="center")
    axes[0].set_title("Candidate volume: v3 removes suffix-collision noise")
    axes[0].set_ylabel("Candidate rows")
    axes[0].grid(axis="y", alpha=.25)
    stack = guardrails.set_index("ruleVersion").loc[RULE_ORDER]
    bottom = np.zeros(len(stack))
    for column, color, label in [
        ("falseMappableCandidateCount", "#E15759", "false mappable"),
        ("highConfidenceFalsePositiveCount", "#F28E2B", "HIGH false positive"),
        ("spanBoundaryFailureCount", "#B07AA1", "span-boundary failure"),
    ]:
        values = stack[column].to_numpy(dtype=float)
        axes[1].bar(labels, values, bottom=bottom, label=label, color=color)
        bottom += values
    axes[1].set_title("Guardrail debt remains after v4")
    axes[1].set_ylabel("Observed count (stacked; different failure checks)")
    axes[1].legend(loc="upper left")
    fig.savefig(out / "pilot_refinement_eda_02_volume_and_guardrails.png", dpi=180, bbox_inches="tight")
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(13, 8), constrained_layout=True)
    ax.scatter(metrics["candidateCount"], metrics["mappableCandidatePrecision"], s=(metrics["candidatePrecision"] * 1700) + 160,
                        c=["#9C755F", "#59A14F", "#4C78A8"], alpha=.85, edgecolor="white", linewidth=2)
    offsets = {"v2_baseline_replay": (8, 8), "v3_area_lexicon_span_boundary": (8, 18), "v4_context_gate_score_rebalance": (8, -28)}
    for _, row in metrics.iterrows():
        label = RULE_LABELS[row.ruleVersion]
        ax.annotate(f"{label}\n{int(row.candidateCount)} candidates", (row.candidateCount, row.mappableCandidatePrecision), xytext=offsets[row.ruleVersion], textcoords="offset points")
    ax.axhline(.85, color="#C73E1D", ls="--", lw=2, label="acceptance threshold (mappable precision)")
    ax.set_xlim(240, 490)
    ax.set_ylim(0, .92)
    ax.set_xlabel("Candidate rows")
    ax.set_ylabel("Mappable candidate precision")
    ax.set_title("Candidate volume vs mappable quality\nBubble area = overall candidate precision (not a release score)")
    ax.legend(loc="lower right")
    fig.savefig(out / "pilot_refinement_eda_03_quality_volume_bubbles.png", dpi=180, bbox_inches="tight")
    plt.close(fig)

    counts = event_cases["diagnosticStatus"].value_counts().reindex([
        "EXACT_MATCH", "SPAN_OR_NORMALIZATION_MISMATCH", "NO_EVENT_CANDIDATE_SAME_BLOCK"
    ], fill_value=0)
    status_labels = ["exact\nmatch", "span / normalization\nmismatch", "no candidate\nsame block"]
    fig, axes = plt.subplots(1, 2, figsize=(18, 9), constrained_layout=True, gridspec_kw={"width_ratios": [1, 2.3]})
    bars = axes[0].bar(status_labels, counts.values, color=["#59A14F", "#E15759", "#BAB0AC"])
    for bar, value in zip(bars, counts.values):
        axes[0].text(bar.get_x() + bar.get_width()/2, value + .35, str(int(value)), ha="center", weight="bold")
    axes[0].set_ylim(0, max(3, int(counts.max()) + 3))
    axes[0].set_ylabel("Gold EVENT rows")
    axes[0].set_title("v4 EVENT Gold → candidate diagnostic\n(block-aligned explanation only)")
    axes[0].text(.5, -.22, "Official metric is set-based\n(articleId, keyType, canonical mention).", transform=axes[0].transAxes, ha="center", fontsize=9)
    axes[1].axis("off")
    mismatch = event_cases.loc[event_cases.diagnosticStatus.ne("EXACT_MATCH"), ["blockIndex", "goldMention", "candidateMentions", "diagnosticCause"]].head(8).copy()
    mismatch["goldMention"] = mismatch["goldMention"].str.slice(0, 32)
    mismatch["candidateMentions"] = mismatch["candidateMentions"].str.slice(0, 20)
    mismatch["diagnosticCause"] = mismatch["diagnosticCause"].str.slice(0, 56)
    table = axes[1].table(cellText=mismatch.values, colLabels=["block", "Gold event", "v4 candidate", "diagnosis"], loc="center", cellLoc="left", colLoc="left", colWidths=[.08, .33, .2, .39])
    table.auto_set_font_size(False)
    table.set_fontsize(9)
    table.scale(1, 2.0)
    axes[1].set_title("Evidence samples: ampersand/space clipping is real, but not the only miss", pad=22)
    fig.savefig(out / "pilot_refinement_eda_04_event_span_diagnosis.png", dpi=180, bbox_inches="tight")
    plt.close(fig)

    report = f"""# Pilot refinement EDA report\n\n## Decision\n\n- Final verdict is **{final['verdict']}**. {final['reason']}\n- The primary acceptance target is mappable-candidate precision ≥ 0.85; observed v2/v3/v4 values are {', '.join(f'{x:.3f}' for x in metrics['mappableCandidatePrecision'])}.\n- Gold has {provenance['totalRows']} APPROVED rows but provenance is `{provenance['goldProvenance']}`: AI-panel review, not domain-expert human review.\n\n## Measured movement\n\n- AREA precision: {metrics.iloc[0].areaPrecision:.3f} → {metrics.iloc[-1].areaPrecision:.3f}.\n- Candidate rows: {int(metrics.iloc[0].candidateCount)} → {int(metrics.iloc[-1].candidateCount)}.\n- v4 improves HIGH false positives from {int(metrics.iloc[1].highConfidenceFalsePositiveCount)} (v3) to {int(metrics.iloc[-1].highConfidenceFalsePositiveCount)}, but candidate and mappable precision remain unchanged from v3.\n- EVENT exact-match precision remains 0.000.\n\n## EVENT diagnosis boundary\n\n- The current regex character class `[가-힣A-Za-z0-9]` excludes spaces and `&`; this produces suffix-side spans such as `베이커리페어` from longer Gold mentions containing `카페&`.\n- The diagnostic also shows no-candidate cases for event names outside the suffix lexicon (for example `빵트레일런`) and strict-substring mismatches such as a dropped year/location prefix. Therefore the ampersand defect is a confirmed cause, but not the sole explanation for EVENT 0.000.\n- The event diagnostic CSV is block-aligned for explanation only. The official evaluation is set-based `(articleId, keyType, canonical mention)`.\n\n## Guardrails\n\n- Provider calls: {final['providerCallsMade']}; coordinates generated: {final['coordinatesGenerated']}; approved HIGH candidates: {final['approvedHighCandidateCount']}.\n- No map/product readiness or production-release claim follows from these local artifacts.\n"""
    (out / "PILOT_REFINEMENT_EDA_REPORT.md").write_text(report, encoding="utf-8")
    return {
        "metrics_rows": len(metrics),
        "event_gold_rows": len(event_cases),
        "event_exact_matches": int(counts.loc["EXACT_MATCH"]),
        "verdict": final["verdict"],
        "output_dir": str(out),
    }
