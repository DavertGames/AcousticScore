# AcoustiScore, David García (DavertBlaze), Medellín, Colombia, 2024
"""Text shared by the HTML and PDF reports."""

from __future__ import annotations

from ..analysis.pipeline import AnalysisResult
from ..scoring.aggregate import CategoryScore, ScoreCard
from ..scoring.diagnosis import Diagnosis

OBJECTIVE_BANNER = (
    "This is an OBJECTIVE measurement score (derived from measured quantities and configurable "
    "thresholds). It is not a prediction of how listeners would rate the speaker."
)

LIMITATIONS = [
    "Room: gating removes reflections but limits the valid low-frequency range to about "
    "1/T_gate (rule of thumb). Below that, data are masked or come from a near-field splice.",
    "Thresholds: most scoring thresholds are engineering placeholders, not published standards. "
    "Their provenance is listed in the table above.",
    "Microphone: calibration accuracy degrades above ~10 kHz and with off-axis placement; a "
    "missing calibration file adds an uncorrected magnitude error.",
    "Distortion: THD at high SPL may include amplifier or interface distortion; the sweep method "
    "cannot give a rigorous THD+N (the value shown is an approximation).",
    "Decay: the waterfall only shows decay inside the reflection-free window; slow resonances "
    "longer than the gate are invisible.",
    "Position, temperature (speed of sound ~0.17 %/degC) and level all change the result; "
    "repeat the measurement to quantify repeatability (docs/validation.md).",
    "Preference models (Olive/Harman) need CTA-2034-style data; see the applicability table.",
]


def category_highlight(c: CategoryScore) -> str:
    """One-line description of the main number behind a category score."""
    ms = [m for m in c.metrics if m.value is not None]
    if not ms:
        return c.reason or "no data"
    if c.name == "extension":
        by = {m.name: m for m in ms}
        return (f"bass -3/-6 dB at {by['bass_f3'].value:.0f}/{by['bass_f6'].value:.0f} Hz, "
                f"treble -3 dB at {by['treble_f3'].value / 1000:.1f} kHz")
    if c.name == "distortion":
        worst = min(ms, key=lambda m: m.score if m.score is not None else 100)
        return f"{worst.name} = {worst.value:.1f} dB"
    m = ms[0]
    return f"{m.name} = {m.value:.2f} {m.unit}"


def why_paragraphs(a: AnalysisResult, card: ScoreCard, diag: Diagnosis) -> list[str]:
    out = [
        f"The composite score is {card.total:.1f} +/- {card.uncertainty:.1f} out of 100 "
        f"({card.grade}). It covers {card.coverage * 100:.0f}% of the configured weights; the "
        f"weighted confidence of the data behind it is {card.confidence * 100:.0f}%."
    ]
    lost = sorted(card.points_lost.items(), key=lambda kv: -kv[1])
    top = [(k, v) for k, v in lost if v >= 0.5][:3]
    if top:
        parts = [f"{card.categories[k].label} ({v:.1f} points lost; "
                 f"{category_highlight(card.categories[k])})" for k, v in top]
        out.append("Most points are lost in: " + "; ".join(parts) + ".")
    else:
        out.append("No category loses more than half a point: nothing stands out as a problem.")
    if diag.findings:
        eq = (" Applying all the suggested EQ filters together would add about "
              f"+{diag.combined_eq_delta:.1f} points (computed by re-scoring the corrected "
              "response).") if diag.combined_eq else ""
        out.append("What is missing is listed below in priority order." + eq +
                   " Gains marked 'assumed' depend on a physical fix whose effect cannot be "
                   "simulated from this measurement.")
    for note in card.notes + a.notes:
        out.append(note)
    return out


def quality_rows(a: AnalysisResult) -> list[tuple[str, str]]:
    q = a.quality
    unit = "dB(A) SPL" if q.noise_floor_is_spl else "dBFS(A)"
    rows = [
        ("Gate", f"{q.gate_ms:.2f} ms ({q.gate_method})"),
        ("Minimum reliable frequency (rule of thumb 1/T)", f"{q.f_min_hz:.0f} Hz"),
        ("Broadband SNR (sweep vs idle noise)", f"{q.snr_db:.1f} dB"),
        ("Impulse-response SNR (peak vs tail noise)", f"{q.ir_snr_db:.1f} dB"),
        ("Idle noise floor", "n/a" if q.noise_floor_dba is None else f"{q.noise_floor_dba:.1f} {unit}"),
        ("Microphone calibration applied", "yes" if q.cal_applied else "NO"),
        ("Absolute SPL calibrated", "yes" if q.spl_calibrated else "no (levels are relative)"),
        ("Loopback channel (absolute delay)", "yes" if q.loopback_used else "no"),
        ("Measured distance (needs loopback)", "n/a" if q.distance_m is None else f"{q.distance_m:.2f} m"),
        ("Near-field splice for bass", "yes" if q.nearfield_used else "no"),
        ("Level steps / horizontal angles", f"{q.n_levels} / {q.n_angles}"),
        ("Repeatability", "not measured" if q.repeatability_db is None else f"{q.repeatability_db:.2f} dB"),
        ("Clipping detected", "YES" if q.clipped else "no"),
    ]
    return rows
