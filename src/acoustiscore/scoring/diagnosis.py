# AcoustiScore, David García (DavertBlaze), Medellín, Colombia, 2024
"""Rule-based diagnosis: observation -> likely cause -> fix -> estimated gain.

The *observation* is always measured. The *cause* is a hypothesis ranked by
frequency range (a single on-axis measurement cannot prove it). The *score
gain* is either **computed** (EQ re-applied to the response and the whole
score recomputed) or **assumed** (a stated physical improvement fed to the
same scoring), and is labelled accordingly.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from ..analysis.pipeline import AnalysisResult
from .aggregate import ScoreCard, ScoringInputs
from .whatif import (
    EQFilter,
    delta_points,
    suggest_bass_shelf,
    suggest_flatness_eq,
    with_directivity_ideal,
    with_distortion_reduced,
    with_eq,
    with_phase_scaled,
    with_ringing_scaled,
)


@dataclass
class Finding:
    category: str
    severity: str  # high | medium | low
    title: str
    observation: str
    cause: str
    fix: str
    delta_points: float
    delta_kind: str  # "computed (EQ re-scored)" | "assumed: ..."
    effort: str  # EQ / DSP | crossover / DSP | mechanical
    confidence: float
    frequency_hz: float | None = None
    eq: list[EQFilter] = field(default_factory=list)

    @property
    def priority(self) -> float:
        return self.delta_points * max(self.confidence, 0.1)


@dataclass
class Diagnosis:
    findings: list[Finding]
    combined_eq: list[EQFilter]
    combined_eq_delta: float


def _bw_oct(q: float) -> float:
    return 2.0 * math.asinh(1.0 / (2.0 * q)) / math.log(2.0)


def cause_for_response(f_hz: float, is_peak: bool) -> tuple[str, str]:
    """(likely physical cause, mechanical remedy) by frequency range."""
    kind = "peak" if is_peak else "dip"
    if f_hz < 150:
        return ("Room-mode/boundary influence, port or driver alignment (low-frequency "
                "response in a normal room is position dependent).",
                "Prefer speaker/listener position changes and room treatment over EQ; "
                "check port tuning against the driver's Qts.")
    if f_hz < 500:
        return ("Baffle-step transition, cabinet/panel resonance or a box mode "
                "(common in the 200-500 Hz region).",
                "Add internal damping (bitumen/foam), brace panels, check baffle width.")
    if f_hz < 1500:
        return ("Cabinet/panel resonance, woofer cone break-up onset or crossover interaction.",
                "Damp and brace the cabinet; check the woofer low-pass slope.")
    if f_hz < 4000:
        return ((("Overlap between drivers around the crossover (summation peak) or " if is_peak
                  else "Driver cancellation around the crossover (misaligned acoustic centres, "
                       "polarity/phase offset) or ") + "baffle diffraction."),
                "Adjust crossover frequency/slope and relative delay; round or felt the baffle "
                "edges to reduce diffraction.")
    if f_hz < 8000:
        return (f"Tweeter dome/waveguide {kind}, baffle-edge diffraction or woofer cone break-up.",
                "Waveguide/horn loading, baffle rounding, or a notch in the woofer low-pass.")
    return (f"Tweeter {kind} (dome resonance or ultrasonic roll-off); microphone calibration "
            "uncertainty is also largest here.",
            "Verify with a calibrated microphone before acting; adjust tweeter pad/shelf.")


def _severity(lost: float) -> str:
    return "high" if lost >= 5.0 else "medium" if lost >= 2.0 else "low"


def _flatness_findings(
    inp: ScoringInputs, card: ScoreCard, cfg: dict[str, Any]
) -> list[Finding]:
    cat = card.categories["flatness"]
    if not cat.available or (cat.score or 100) >= 92:
        return []
    v = inp.view
    lo, hi = cfg["categories"]["flatness"]["band_hz"]
    lo = lo if v.lf_from_splice else max(lo, v.f_min_hz)
    mask = (v.freqs >= lo) & (v.freqs <= hi)
    target = float(np.mean(v.l6[mask]))
    filters = suggest_flatness_eq(inp, cfg["categories"]["flatness"])
    found: list[Finding] = []
    for flt in filters:
        dev = float(np.interp(flt.f0_hz, v.freqs, v.l6)) - target
        is_peak = dev > 0
        cause, mech = cause_for_response(flt.f0_hz, is_peak)
        d = delta_points(inp, with_eq(inp, [flt]), cfg)
        shape = "peak" if is_peak else "dip"
        found.append(Finding(
            "flatness", _severity(card.points_lost.get("flatness", 0.0) * 0.5),
            f"Broad {shape} near {flt.f0_hz:.0f} Hz",
            f"{dev:+.1f} dB {shape} (about {_bw_oct(flt.q):.1f} octave wide) at {flt.f0_hz:.0f} Hz "
            f"relative to the {lo:.0f}-{hi:.0f} Hz mean; band sigma = "
            f"{cat.metrics[0].value:.2f} dB.",
            cause,
            f"Parametric EQ: {flt.describe()}. " + (
                "" if is_peak or abs(flt.gain_db) < 3.0 else "Boost is capped; deep dips are "
                "usually cancellations and EQ cannot fill them. ") + f"Mechanical: {mech}",
            d, "computed (EQ re-scored)", "EQ / DSP", cat.confidence, flt.f0_hz, [flt]))
    return found


def _extension_findings(
    inp: ScoringInputs, card: ScoreCard, cfg: dict[str, Any]
) -> list[Finding]:
    cat = card.categories["extension"]
    by = {m.name: m for m in cat.metrics}
    found: list[Finding] = []
    bass_scores = [by[k].score for k in ("bass_f3", "bass_f6") if by[k].score is not None]
    if bass_scores and float(np.mean(bass_scores)) < 90:
        f3, f6 = by["bass_f3"].value, by["bass_f6"].value
        shelf = suggest_bass_shelf(inp, cfg)
        d = delta_points(inp, with_eq(inp, [shelf]), cfg) if shelf else 0.0
        fix = ("Mechanical/alignment: larger enclosure volume or lower port tuning (check the "
               "driver's Fs and Qts), or a driver with lower Fs. ")
        if shelf:
            fix += (f"DSP: {shelf.describe()} plus a subsonic high-pass near {0.7 * f3:.0f} Hz. "
                    f"A {shelf.gain_db:.0f} dB boost needs about {10 ** (shelf.gain_db / 20):.1f}x "
                    "the excursion: verify driver Xmax and amplifier headroom (the score gain "
                    "assumes the driver can deliver it).")
        found.append(Finding(
            "extension", _severity(card.points_lost.get("extension", 0.0) * 0.6),
            "Limited bass extension",
            f"-3 dB at {f3:.0f} Hz and -6 dB at {f6:.0f} Hz re the 300 Hz-10 kHz mean "
            f"(source: {by['bass_f3'].detail.split('.')[0].replace('Source: ', '')}).",
            "Driver and box size set the cutoff (Fs, Qtc, port tuning); the roll-off slope "
            "(12 vs 24 dB/oct) distinguishes sealed from ported alignments.",
            fix, d, "computed (EQ re-scored, assumes the driver can deliver the boost)",
            "EQ / DSP" if shelf else "mechanical", by["bass_f3"].confidence, f3,
            [shelf] if shelf else []))
    tre = [by[k].score for k in ("treble_f3", "treble_f6") if by[k].score is not None]
    if tre and float(np.mean(tre)) < 90:
        f3 = by["treble_f3"].value
        shelf = EQFilter("highshelf", float(max(f3 * 0.7, 3000.0)), 3.0, 0.7)
        d = delta_points(inp, with_eq(inp, [shelf]), cfg)
        usable = d > 0.05  # never recommend an EQ that lowers the score
        found.append(Finding(
            "extension", _severity(card.points_lost.get("extension", 0.0) * 0.4),
            "Treble extension limited",
            f"-3 dB at {f3:.0f} Hz and -6 dB at {by['treble_f6'].value:.0f} Hz.",
            "Tweeter size/dome material, a low-pass in the tweeter filter, or beaming.",
            (f"DSP: {shelf.describe()}. Check with a calibrated mic above 10 kHz and mind tweeter "
             "power handling." if usable else
             "A simple treble shelf does not raise the score here; look at the tweeter and its "
             "low-pass filter instead."),
            d if usable else 0.0, "computed (EQ re-scored)", "EQ / DSP" if usable else "mechanical",
            0.8, f3, [shelf] if usable else []))
    return found


def _distortion_findings(
    a: AnalysisResult, inp: ScoringInputs, card: ScoreCard, cfg: dict[str, Any]
) -> list[Finding]:
    cat = card.categories["distortion"]
    if not cat.available or (cat.score or 100) >= 90 or not inp.distortion:
        return []
    dc = cfg["categories"]["distortion"]
    d = max(inp.distortion, key=lambda x: x.level_dbfs)
    lo, hi = dc["band_hz"]
    mask = (d.freqs >= max(lo, d.valid_from_hz)) & (d.freqs <= hi)
    rms = {n: float(np.sqrt(np.nanmean(10 ** (d.harmonics_db[n][mask] / 10)))) for n in d.orders}
    dom = max(rms, key=lambda n: rms[n])
    i_pk = int(np.nanargmax(np.where(mask, d.thd_db, -np.inf)))
    f_pk, thd_pk = float(d.freqs[i_pk]), float(d.thd_db[i_pk])
    label = f"{d.spl_db:.0f} dB SPL" if d.spl_db is not None else f"{d.level_dbfs:g} dBFS"
    if f_pk < 300:
        cause = ("Excursion-related nonlinearity (Bl(x), Kms(x)) or port compression/turbulence. "
                 + ("Odd-order (H3) dominance points to symmetric suspension/motor limits."
                    if dom % 2 else "Even-order (H2) dominance points to motor/suspension asymmetry."))
        fix = (f"Subsonic high-pass 4th order near {max(f_pk * 0.5, 20):.0f} Hz, add a limiter "
               "(about 6 dB less drive), or a driver with larger Xmax / a bigger port.")
        effort, reduction = "EQ / DSP", 6.0
    else:
        cause = ("Mid/high-frequency nonlinearity: a driver working too close to its low-pass "
                 "or high-pass corner, cone break-up, or rubbing/buzzing parts.")
        fix = ("Move the crossover away from the problem band or raise its slope; check for "
               "loose parts, port noise and cabinet buzz.")
        effort, reduction = "crossover / DSP", 6.0
    new = delta_points(inp, with_distortion_reduced(inp, reduction, f_pk * 1.5), cfg)
    return [Finding(
        "distortion", _severity(card.points_lost.get("distortion", 0.0)),
        f"Distortion at {label}",
        f"THD peaks at {thd_pk:.1f} dB ({10 ** (thd_pk / 20) * 100:.2f} %) near {f_pk:.0f} Hz; "
        f"H{dom} dominates the {lo:.0f}-{hi:.0f} Hz band at {label}.",
        cause, fix, new, f"assumed: harmonics below {f_pk * 1.5:.0f} Hz reduced by {reduction:.0f} dB",
        effort, cat.confidence, f_pk)]


def _phase_findings(
    inp: ScoringInputs, card: ScoreCard, cfg: dict[str, Any]
) -> list[Finding]:
    cat = card.categories["phase_gd"]
    if not cat.available or (cat.score or 100) >= 92:
        return []
    ph = inp.phase
    m = {x.name: x for x in cat.metrics}
    gd = m["excess_gd"]
    f_w = float(gd.extras.get("worst_freq_hz", 0.0))
    band = (ph.freqs >= max(inp.view.f_min_hz, ph.band_hz[0])) & (ph.freqs <= ph.band_hz[1])
    i = int(np.argmax(np.where(band, np.abs(ph.excess_gd_s), 0.0)))
    f_pk = float(ph.freqs[i])
    gd_ms = float(abs(ph.excess_gd_s[i]) * 1e3)
    d = delta_points(inp, with_phase_scaled(inp, 0.3), cfg)
    if (gd.score or 0.0) >= 90.0:  # delay is inaudible by our curve; only phase rotation is large
        return [Finding(
            "phase_gd", "low", "Phase rotation (group delay below threshold)",
            f"RMS excess phase {m['excess_phase_rms'].value:.0f} deg, but excess group delay stays "
            f"<= {gd_ms:.2f} ms (below the audibility curve).",
            "Mild all-pass behaviour from the crossover/driver offset. Phase alone is a weak "
            "audibility predictor; treat as low priority.",
            "Optional: small time-alignment or an all-pass section in DSP; do not trade magnitude "
            "accuracy for it.", d, "assumed: excess group delay and phase reduced by 70 %",
            "crossover / DSP", cat.confidence * 0.7, f_pk)]
    return [Finding(
        "phase_gd", _severity(card.points_lost.get("phase_gd", 0.0)),
        f"Excess group delay near {f_pk:.0f} Hz",
        f"Excess group delay up to {gd_ms:.2f} ms at {f_pk:.0f} Hz (worst vs threshold at "
        f"{f_w:.0f} Hz); RMS excess phase {m['excess_phase_rms'].value:.0f} deg.",
        "Crossover misalignment: acoustic-centre offset between drivers, a higher-order "
        "crossover, or all-pass behaviour from the filters/enclosure.",
        f"Time-align the drivers (delay the leading one by about {gd_ms:.2f} ms, i.e. "
        f"{gd_ms * 0.343:.0f} cm of acoustic path) and re-check polarity; consider a linear-phase "
        "crossover in DSP.", d, "assumed: excess group delay and phase reduced by 70 %",
        "crossover / DSP", cat.confidence, f_pk)]


def _resonance_findings(
    inp: ScoringInputs, card: ScoreCard, cfg: dict[str, Any]
) -> list[Finding]:
    cat = card.categories["resonances"]
    out: list[Finding] = []
    for p in sorted(card.peaks, key=lambda x: -x.penalty)[:3]:
        cause, mech = cause_for_response(p.f0_hz, True)
        q_eq = float(np.clip(0.75 * p.q_est, 0.8, 8.0))
        best: tuple[float, EQFilter | None] = (0.0, None)
        for frac in (1.0, 0.75, 0.5):  # never recommend a cut that lowers the score
            flt = EQFilter("peak", p.f0_hz, -min(p.prominence_db, 8.0) * frac, q_eq)
            d = delta_points(inp, with_eq(inp, [flt]), cfg)
            if d > best[0] + 0.05:
                best = (d, flt)
        d, flt = best
        fix = (f"Notch EQ: {flt.describe()}. " if flt else
               "No EQ recommended: cutting it would lower the score (the surrounding response "
               "is already below the target). ") + f"Mechanical: {mech}"
        out.append(Finding(
            "resonances", _severity(p.penalty / 2.5),
            f"Resonance at {p.f0_hz:.0f} Hz",
            f"{p.prominence_db:+.1f} dB peak over the local baseline at {p.f0_hz:.0f} Hz, "
            f"Q about {p.q_est:.1f} (lower bound: limited by the gate resolution).",
            cause, fix, d, "computed (EQ re-scored)", "EQ / DSP" if flt else "mechanical",
            cat.confidence, p.f0_hz, [flt] if flt else []))
    dec = next((x for x in cat.metrics if x.name == "ringing_excess"), None)
    if dec and dec.score is not None and dec.score < 80:
        d = delta_points(inp, with_ringing_scaled(inp, 0.5), cfg)
        out.append(Finding(
            "resonances", "medium", "Slow decay (ringing)",
            f"Excess ringing of {dec.value:.1f} dB at t_ref over a smooth reference.",
            "Under-damped cabinet panels, port resonance or driver break-up that EQ cannot fix.",
            "Add damping material, brace the cabinet, check port length/flare.",
            d, "assumed: excess ringing halved", "mechanical", dec.confidence, None))
    return out


def _directivity_findings(
    inp: ScoringInputs, card: ScoreCard, cfg: dict[str, Any]
) -> list[Finding]:
    cat = card.categories["directivity"]
    if not cat.available or (cat.score or 100) >= 85 or inp.directivity is None:
        return []
    dr = inp.directivity
    d = delta_points(inp, with_directivity_ideal(inp), cfg)
    return [Finding(
        "directivity", _severity(card.points_lost.get("directivity", 0.0)),
        "Irregular off-axis behaviour",
        f"Off-axis irregularity {dr.irregularity_db:.2f} dB RMS and DI residual "
        f"{dr.di_residual_db:.2f} dB RMS (horizontal angles {dr.angles_deg}).",
        "Crossover lobing (driver spacing vs wavelength), baffle diffraction or an abrupt "
        "directivity mismatch between woofer and tweeter.",
        "Move the crossover to a frequency where both drivers have similar directivity, "
        "use a waveguide on the tweeter, or round the baffle edges.",
        d, "assumed: irregularity and DI residual removed (upper bound)",
        "mechanical", cat.confidence, None)]


def diagnose(
    a: AnalysisResult, inp: ScoringInputs, card: ScoreCard, cfg: dict[str, Any]
) -> Diagnosis:
    """All findings, sorted by estimated gain x confidence."""
    findings: list[Finding] = []
    findings += _flatness_findings(inp, card, cfg)
    findings += _extension_findings(inp, card, cfg)
    findings += _distortion_findings(a, inp, card, cfg)
    findings += _phase_findings(inp, card, cfg)
    findings += _resonance_findings(inp, card, cfg)
    findings += _directivity_findings(inp, card, cfg)
    findings.sort(key=lambda f: -f.priority)
    eq: list[EQFilter] = []
    for f in findings:  # skip filters within 1/3 octave of an existing one (overlap)
        if not f.delta_kind.startswith("computed"):
            continue
        for flt in f.eq:
            if all(abs(math.log2(flt.f0_hz / e.f0_hz)) > 1.0 / 3.0 or flt.kind != e.kind for e in eq):
                eq.append(flt)
    delta = delta_points(inp, with_eq(inp, eq), cfg) if eq else 0.0
    return Diagnosis(findings, eq, delta)
