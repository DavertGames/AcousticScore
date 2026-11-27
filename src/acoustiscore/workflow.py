# AcoustiScore, David García (DavertBlaze), Medellín, Colombia, 2024
"""High-level API: session -> analysis -> score -> diagnosis (-> report)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .analysis.calibration import MicCalibration
from .analysis.pipeline import AnalysisResult, analyze_session
from .config import AnalysisConfig, load_scoring_config
from .report import write_reports
from .scoring.aggregate import ScoreCard, ScoringInputs, compute_scorecard, inputs_from_analysis
from .scoring.diagnosis import Diagnosis, diagnose
from .scoring.olive import OliveAssessment, assess_olive
from .session import Session


@dataclass
class Evaluation:
    """Everything produced from one session."""

    analysis: AnalysisResult
    inputs: ScoringInputs
    card: ScoreCard
    diagnosis: Diagnosis
    olive: OliveAssessment
    scoring_cfg: dict[str, Any]


def evaluate(
    session: Session,
    weights: str | Path | None = None,
    config: AnalysisConfig | None = None,
    cal: MicCalibration | None = None,
    repeatability_db: float | None = None,
) -> Evaluation:
    """Run the full pipeline on ``session`` with optional YAML ``weights``."""
    cfg = load_scoring_config(weights)
    analysis = analyze_session(session, config, cal)
    if repeatability_db is not None:
        analysis.quality.repeatability_db = repeatability_db
    inputs = inputs_from_analysis(analysis)
    card = compute_scorecard(inputs, cfg)
    return Evaluation(analysis, inputs, card, diagnose(analysis, inputs, card, cfg),
                      assess_olive(analysis), cfg)


def write_evaluation_reports(
    ev: Evaluation, out_dir: str | Path, formats: tuple[str, ...] = ("html",), title: str | None = None
) -> list[Path]:
    name = title or f"AcoustiScore report: {ev.analysis.session_name}"
    return write_reports(out_dir, ev.analysis, ev.card, ev.diagnosis, ev.olive, ev.scoring_cfg,
                         formats, name)


def summary_text(ev: Evaluation, max_findings: int = 4) -> str:
    """Compact console summary."""
    c = ev.card
    q = ev.analysis.quality
    lines = [
        f"AcoustiScore: {c.total:.1f} / 100 (+/- {c.uncertainty:.1f}) - {c.grade}",
        f"  coverage {c.coverage * 100:.0f}%, confidence {c.confidence * 100:.0f}%, "
        f"gate {q.gate_ms:.1f} ms (f_min {q.f_min_hz:.0f} Hz), SNR {q.snr_db:.0f} dB",
        "",
    ]
    for cat in c.categories.values():
        if cat.available:
            lines.append(f"  {cat.label:<34s} {cat.score:5.1f}   weight {cat.effective_weight * 100:3.0f}%")
        else:
            lines.append(f"  {cat.label:<34s}   n/a   ({cat.reason})")
    if ev.diagnosis.findings:
        lines += ["", "Top improvements (estimated gain):"]
        for f in ev.diagnosis.findings[:max_findings]:
            lines.append(f"  +{f.delta_points:4.1f}  [{f.severity}] {f.title}")
        if ev.diagnosis.combined_eq:
            lines.append(f"  Combined EQ suggestion: about +{ev.diagnosis.combined_eq_delta:.1f} points")
    lines += ["", ev.olive.verdict]
    return "\n".join(lines)


__all__ = ["Evaluation", "evaluate", "summary_text", "write_evaluation_reports"]
