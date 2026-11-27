# AcoustiScore, David García (DavertBlaze), Medellín, Colombia, 2024
"""Self-contained HTML report (images embedded as base64, no external files)."""

from __future__ import annotations

import base64
import datetime as dt
from html import escape as e
from typing import Any

from .._version import __version__
from ..analysis.pipeline import AnalysisResult
from ..scoring.aggregate import ScoreCard
from ..scoring.diagnosis import Diagnosis
from ..scoring.olive import OliveAssessment
from . import plots
from .content import (
    LIMITATIONS,
    OBJECTIVE_BANNER,
    category_highlight,
    quality_rows,
    why_paragraphs,
)

CSS = """
:root{--bg:#fff;--fg:#111827;--muted:#6b7280;--card:#f3f4f6;--line:#e5e7eb;--ok:#16a34a;--warn:#ea580c;--bad:#dc2626;--acc:#2563eb}
@media (prefers-color-scheme:dark){:root{--bg:#0f172a;--fg:#e5e7eb;--muted:#94a3b8;--card:#1e293b;--line:#334155;--acc:#60a5fa}}
body{margin:0;background:var(--bg);color:var(--fg);font:15px/1.5 system-ui,-apple-system,Segoe UI,Roboto,sans-serif}
main{max-width:980px;margin:0 auto;padding:24px 16px 64px}
h1{margin:0 0 4px;font-size:28px}h2{margin:36px 0 10px;font-size:20px;border-bottom:1px solid var(--line);padding-bottom:4px}
.sub{color:var(--muted)}.banner{background:var(--card);border-left:4px solid var(--acc);padding:10px 14px;margin:16px 0;border-radius:4px}
.score{display:flex;gap:24px;align-items:center;flex-wrap:wrap;background:var(--card);padding:18px 22px;border-radius:10px}
.big{font-size:64px;font-weight:700;line-height:1}.big small{font-size:22px;font-weight:400;color:var(--muted)}
table{border-collapse:collapse;width:100%;font-size:13.5px}th,td{border-bottom:1px solid var(--line);padding:6px 8px;text-align:left;vertical-align:top}
th{background:var(--card)}.wrap{overflow-x:auto}img{max-width:100%;height:auto;border-radius:6px}
.sev-high{color:var(--bad);font-weight:600}.sev-medium{color:var(--warn);font-weight:600}.sev-low{color:var(--muted);font-weight:600}
.pill{display:inline-block;padding:1px 8px;border-radius:99px;background:var(--card);font-size:12px}
code{background:var(--card);padding:1px 5px;border-radius:4px}footer{margin-top:40px;color:var(--muted);font-size:12px}
"""


def _img(png: bytes | None, alt: str) -> str:
    if png is None:
        return ""
    b64 = base64.b64encode(png).decode("ascii")
    return f'<p><img alt="{e(alt)}" src="data:image/png;base64,{b64}"></p>'


def _table(headers: list[str], rows: list[list[str]]) -> str:
    head = "".join(f"<th>{e(h)}</th>" for h in headers)
    body = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows)
    return f'<div class="wrap"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'


def build_html(
    a: AnalysisResult,
    card: ScoreCard,
    diag: Diagnosis,
    olive: OliveAssessment,
    cfg: dict[str, Any],
    title: str = "AcoustiScore report",
) -> str:
    """Render the full report as one HTML string."""
    stamp = dt.datetime.now().strftime("%Y-%m-%d %H:%M")
    why = "".join(f"<p>{e(p)}</p>" for p in why_paragraphs(a, card, diag))

    cat_rows = []
    for c in card.categories.values():
        if c.available:
            cat_rows.append([
                e(c.label), f"{c.score:.0f}", f"{c.effective_weight * 100:.0f}%",
                f"{c.effective_weight * (100 - (c.score or 0)):.1f}", f"{c.confidence * 100:.0f}%",
                e(category_highlight(c)), e(c.provenance.get("thresholds", "?")),
            ])
        else:
            cat_rows.append([e(c.label), "n/a", "0%", "-", "-", e(c.reason),
                             e(c.provenance.get("thresholds", "?"))])

    f_rows = []
    for i, f in enumerate(diag.findings, 1):
        gain = f"+{f.delta_points:.1f}" if f.delta_points >= 0.05 else "~0"
        f_rows.append([
            str(i), f'<span class="sev-{f.severity}">{e(f.severity)}</span>', f"<b>{e(f.title)}</b>",
            e(f.observation), e(f.cause), e(f.fix),
            f"<b>{gain}</b><br><span class='sub'>{e(f.delta_kind)}</span><br>"
            f"<span class='pill'>{e(f.effort)}</span>",
        ])
    findings = (_table(["#", "Severity", "Issue", "Observed in the data", "Likely physical cause",
                        "Suggested fix", "Estimated gain (points)"], f_rows)
                if f_rows else "<p>No category scores low enough to need a fix.</p>")
    if diag.combined_eq:
        findings += ("<p><b>Combined EQ</b> (overlapping filters merged): "
                     + e("; ".join(x.describe() for x in diag.combined_eq))
                     + f" &rarr; about <b>+{diag.combined_eq_delta:.1f}</b> points when re-scored "
                     "(individual gains overlap and do not add up).</p>")

    metric_rows = []
    for c in card.categories.values():
        for m in c.metrics:
            val = "n/a" if m.value is None else f"{m.value:.2f} {e(m.unit)}"
            sc = "n/a" if m.score is None else f"{m.score:.0f}"
            metric_rows.append([e(c.label), e(m.name), val, sc, f"{m.confidence * 100:.0f}%",
                                e(m.formula), e(m.detail)])
    prov_rows = [[e(c.label), e(c.provenance.get("method", "?")), e(c.provenance.get("thresholds", "?")),
                  e("; ".join(c.references)), e(c.note)] for c in card.categories.values()]

    sev = {"pass": "low", "warn": "medium", "fail": "high"}
    chk_rows = [[e(c.name), f'<span class="sev-{sev[c.status]}">{c.status}</span>', e(c.message)]
                for c in a.quality.checks if c.status != "pass"] or [["all checks", "pass", ""]]
    olive_rows = [[e(t.name), e(t.status), "-" if t.value is None else f"{t.value:.2f}",
                   e(t.requirement), e(t.note)] for t in olive.terms]

    parts = [
        "<!doctype html><html lang='en'><head><meta charset='utf-8'>"
        f"<meta name='viewport' content='width=device-width,initial-scale=1'><title>{e(title)}</title>"
        f"<style>{CSS}</style></head><body><main>",
        f"<h1>{e(title)}</h1><div class='sub'>Session <code>{e(a.session_name)}</code> &middot; "
        f"{stamp} &middot; AcoustiScore {__version__}</div>",
        f"<div class='banner'>{e(OBJECTIVE_BANNER)}</div>",
        f"<div class='score'><div class='big'>{card.total:.0f}<small> / 100</small></div><div>"
        f"<div style='font-size:22px;font-weight:600'>{e(card.grade)}</div>"
        f"<div class='sub'>+/- {card.uncertainty:.1f} points (measurement uncertainty, Monte Carlo)</div>"
        f"<div class='sub'>Coverage {card.coverage * 100:.0f}% &middot; "
        f"confidence {card.confidence * 100:.0f}%</div>"
        "</div></div>",
        "<h2>Why this score?</h2>", why,
        _img(plots.plot_scores(card), "Score by category"),
        _table(["Category", "Score", "Weight", "Points lost", "Confidence", "Key number",
                "Threshold provenance"], cat_rows),
        "<h2>What is missing? Prioritised improvements</h2>", findings,
        "<h2>Measurements</h2>",
        _img(plots.plot_response(a), "Frequency response"),
        _img(plots.plot_phase(a, cfg), "Phase and group delay"),
        _img(plots.plot_distortion(a), "Distortion"),
        _img(plots.plot_waterfall(a), "Waterfall"),
        _img(plots.plot_ir(a), "Impulse response"),
        _img(plots.plot_directivity(a), "Directivity"),
        "<h2>Metric details (formulas)</h2>",
        _table(["Category", "Metric", "Value", "Score", "Confidence", "Formula", "Note"], metric_rows),
        "<h2>Thresholds: provenance and references</h2>",
        "<p>sourced = taken from a cited standard/paper; derived = obtained from data; "
        "<b>placeholder</b> = engineering starting point without published backing.</p>",
        _table(["Category", "Method", "Thresholds", "References", "Note"], prov_rows),
        "<h2>Measurement quality</h2>",
        _table(["Item", "Value"], [[e(k), e(v)] for k, v in quality_rows(a)]),
        "<h3>Pre-measurement checks (non-pass only)</h3>", _table(["Check", "Status", "Message"], chk_rows),
        "<h2>Preference model (Olive/Harman) applicability</h2>",
        f"<p><b>{e(olive.verdict)}</b></p>",
        _table(["Term", "Status", "Value", "Requires", "Note"], olive_rows),
        "".join(f"<p class='sub'>{e(c)}</p>" for c in olive.caveats),
        "<h2>Limitations</h2><ul>" + "".join(f"<li>{e(x)}</li>" for x in LIMITATIONS) + "</ul>",
        "<footer>AcoustiScore &copy; 2024 David Garc&iacute;a (DavertBlaze), Medell&iacute;n, Colombia. "
        "MIT license.</footer></main></body></html>",
    ]
    return "".join(parts)
