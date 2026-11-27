# AcoustiScore, David García (DavertBlaze), Medellín, Colombia, 2024
"""Report generation (HTML always, PDF when ReportLab is installed)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ..analysis.pipeline import AnalysisResult
from ..scoring.aggregate import ScoreCard
from ..scoring.diagnosis import Diagnosis
from ..scoring.olive import OliveAssessment
from .html import build_html
from .pdf import write_pdf


def write_reports(
    out_dir: str | Path,
    a: AnalysisResult,
    card: ScoreCard,
    diag: Diagnosis,
    olive: OliveAssessment,
    cfg: dict[str, Any],
    formats: tuple[str, ...] = ("html",),
    title: str = "AcoustiScore report",
) -> list[Path]:
    """Write the requested report formats; returns the created paths."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    paths: list[Path] = []
    if "html" in formats:
        p = out / "report.html"
        p.write_text(build_html(a, card, diag, olive, cfg, title), encoding="utf-8")
        paths.append(p)
    if "pdf" in formats:
        paths.append(write_pdf(out / "report.pdf", a, card, diag, olive, cfg, title))
    return paths


__all__ = ["build_html", "write_pdf", "write_reports"]
