# AcoustiScore, David García (DavertBlaze), Medellín, Colombia, 2024
"""PDF report (ReportLab, optional dependency: ``pip install acoustiscore[pdf]``)."""

from __future__ import annotations

import io
from pathlib import Path
from typing import Any

from ..analysis.pipeline import AnalysisResult
from ..scoring.aggregate import ScoreCard
from ..scoring.diagnosis import Diagnosis
from ..scoring.olive import OliveAssessment
from . import plots
from .content import LIMITATIONS, OBJECTIVE_BANNER, quality_rows, why_paragraphs

_REPLACE = {"≥": ">=", "≤": "<=", "→": "->", "≈": "~", "−": "-", "Δ": "Delta", "σ": "sigma",
            "±": "+/-", "×": "x", "–": "-", "—": "-", "µ": "u"}


def _latin(text: str) -> str:
    """Helvetica only covers Latin-1: map the few symbols we use, drop the rest."""
    for k, v in _REPLACE.items():
        text = text.replace(k, v)
    return text.encode("latin-1", "replace").decode("latin-1")


def _safe(text: str) -> str:
    """Plain text -> ReportLab paragraph markup (escapes &, < and >)."""
    return _latin(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def write_pdf(
    path: str | Path,
    a: AnalysisResult,
    card: ScoreCard,
    diag: Diagnosis,
    olive: OliveAssessment,
    cfg: dict[str, Any],
    title: str = "AcoustiScore report",
) -> Path:
    try:
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
        from reportlab.lib.units import mm
        from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    except ImportError as exc:
        raise RuntimeError("PDF output needs ReportLab: pip install 'acoustiscore[pdf]'") from exc

    ss = getSampleStyleSheet()
    body = ParagraphStyle("b", parent=ss["BodyText"], fontSize=9, leading=12)
    small = ParagraphStyle("s", parent=body, fontSize=7.5, leading=9.5)
    h2 = ParagraphStyle("h2", parent=ss["Heading2"], spaceBefore=10, spaceAfter=4)
    width = A4[0] - 30 * mm

    def para(t: str, st=body) -> Paragraph:
        return Paragraph(_safe(t), st)

    def markup(t: str, st=body) -> Paragraph:
        """Caller guarantees that dynamic values inside ``t`` went through ``_safe``."""
        return Paragraph(_latin(t), st)

    def img(png: bytes | None) -> list:
        if png is None:
            return []
        from PIL import Image as _PILImage  # ReportLab depends on Pillow
        w, h = _PILImage.open(io.BytesIO(png)).size
        return [Image(io.BytesIO(png), width=width, height=width * h / w), Spacer(1, 4)]

    def table(rows: list[list[str]], widths: list[float], header: bool = True) -> Table:
        data = [[para(c, small) for c in r] for r in rows]
        t = Table(data, colWidths=[w * width for w in widths], repeatRows=1 if header else 0)
        style = [("GRID", (0, 0), (-1, -1), 0.25, colors.lightgrey), ("VALIGN", (0, 0), (-1, -1), "TOP")]
        if header:
            style.append(("BACKGROUND", (0, 0), (-1, 0), colors.whitesmoke))
        t.setStyle(TableStyle(style))
        return t

    story: list = [
        markup(f"<b>{_safe(title)}</b>", ss["Title"]),
        para(f"Session {a.session_name}. AcoustiScore (c) 2024 David García (DavertBlaze), "
             "Medellín, Colombia."),
        Spacer(1, 6), para(OBJECTIVE_BANNER),
        Spacer(1, 6),
        markup(f"<font size=30><b>{card.total:.0f}</b></font> / 100 &nbsp; "
               f"<b>{_safe(card.grade)}</b> &nbsp; (+/- {card.uncertainty:.1f} points; "
               f"coverage {card.coverage * 100:.0f}%, confidence {card.confidence * 100:.0f}%)"),
        para("Why this score?", h2),
    ]
    story += [para(p) for p in why_paragraphs(a, card, diag)]
    story += img(plots.plot_scores(card))
    rows = [["Category", "Score", "Weight", "Pts lost", "Conf.", "Thresholds"]]
    for c in card.categories.values():
        if c.available:
            rows.append([c.label, f"{c.score:.0f}", f"{c.effective_weight * 100:.0f}%",
                         f"{c.effective_weight * (100 - (c.score or 0)):.1f}",
                         f"{c.confidence * 100:.0f}%", c.provenance.get("thresholds", "?")])
        else:
            rows.append([c.label, "n/a", "0%", "-", "-", c.provenance.get("thresholds", "?")])
    story.append(table(rows, [0.38, 0.1, 0.1, 0.1, 0.1, 0.22]))
    story.append(para("What is missing? Prioritised improvements", h2))
    if diag.findings:
        frows = [["#", "Issue", "Observed", "Likely cause", "Fix", "Gain"]]
        for i, f in enumerate(diag.findings, 1):
            frows.append([str(i), f"[{f.severity}] {f.title}", f.observation, f.cause, f.fix,
                          f"+{f.delta_points:.1f} pts ({f.delta_kind})"])
        story.append(table(frows, [0.04, 0.14, 0.2, 0.2, 0.28, 0.14]))
        if diag.combined_eq:
            story.append(para("Combined EQ: " + "; ".join(x.describe() for x in diag.combined_eq)
                              + f" -> about +{diag.combined_eq_delta:.1f} points (re-scored)."))
    else:
        story.append(para("No category scores low enough to need a fix."))
    story.append(para("Measurements", h2))
    for png in (plots.plot_response(a), plots.plot_phase(a, cfg), plots.plot_distortion(a),
                plots.plot_waterfall(a), plots.plot_ir(a), plots.plot_directivity(a)):
        story += img(png)
    story.append(para("Measurement quality", h2))
    story.append(table([["Item", "Value"], *[[k, v] for k, v in quality_rows(a)]], [0.55, 0.45]))
    story.append(para("Preference model (Olive/Harman) applicability", h2))
    story.append(para(olive.verdict))
    story.append(table([["Term", "Status", "Value", "Note"],
                        *[[t.name, t.status, "-" if t.value is None else f"{t.value:.2f}", t.note]
                          for t in olive.terms]], [0.12, 0.14, 0.08, 0.66]))
    story.append(para("Limitations", h2))
    story += [para("- " + x) for x in LIMITATIONS]

    out = Path(path)
    SimpleDocTemplate(str(out), pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm,
                      topMargin=15 * mm, bottomMargin=15 * mm, title=title,
                      author="David García (DavertBlaze)").build(story)
    return out
