# AcoustiScore, David García (DavertBlaze), Medellín, Colombia, 2024
"""Metric computation. Every metric states its formula, value, 0-100 score
and a confidence in [0, 1]. Thresholds come from the scoring YAML; see the
``provenance`` field there (most are placeholders)."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

import numpy as np
from scipy.signal import find_peaks, peak_widths

from ..analysis.csd import CSDResult
from ..analysis.directivity import DirectivityResult
from ..analysis.distortion import DistortionResult
from ..analysis.phase import PhaseResult
from ..datatypes import FloatArray


@dataclass
class MetricResult:
    name: str
    value: float | None
    unit: str
    score: float | None  # 0..100, None when not computable
    confidence: float
    formula: str
    detail: str = ""
    extras: dict[str, Any] = field(default_factory=dict)


@dataclass
class ResponseView:
    """Response-derived arrays used by flatness / extension / resonances.
    Separate from the analysis result so what-if EQ can modify them."""

    freqs: FloatArray
    l6: FloatArray  # 1/6 octave (scoring)
    l12: FloatArray  # 1/12 octave (resonance detection)
    l3: FloatArray  # 1/3 octave (extension)
    l_base: FloatArray  # 1 octave (baseline for peak prominence)
    bass_l3: FloatArray  # curve used for bass extension
    bass_confidence: float
    f_min_hz: float
    lf_from_splice: bool
    fs: int = 48_000


@dataclass
class Peak:
    f0_hz: float
    prominence_db: float
    q_est: float
    width_oct: float
    penalty: float


# --------------------------------------------------------------------------- #
def linear_score(value: float, best: float, worst: float) -> float:
    """100 at ``best``, 0 at ``worst`` (either ordering), linear and clipped."""
    t = (value - best) / (worst - best)
    return 100.0 * (1.0 - min(max(t, 0.0), 1.0))


def log_score(freq_hz: float, best_hz: float, worst_hz: float) -> float:
    return linear_score(math.log10(freq_hz), math.log10(best_hz), math.log10(worst_hz))


def _band(freqs: FloatArray, lo: float, hi: float) -> FloatArray:
    return (freqs >= lo) & (freqs <= hi)


def _ppo(freqs: FloatArray) -> float:
    return 1.0 / math.log2(freqs[1] / freqs[0])


# ------------------------------- flatness ----------------------------------- #
def flatness_metric(view: ResponseView, cfg: dict[str, Any]) -> MetricResult:
    lo, hi = cfg["band_hz"]
    full_octaves = math.log2(hi / lo)
    lo_eff = lo if view.lf_from_splice else max(lo, view.f_min_hz)
    mask = _band(view.freqs, lo_eff, hi)
    if np.sum(mask) < 8:
        return MetricResult("flatness_sigma", None, "dB", None, 0.0,
                            "std(L_1/6oct) over band", "Band not covered by valid data.")
    sigma = float(np.std(view.l6[mask]))
    coverage = math.log2(hi / lo_eff) / full_octaves
    conf = coverage * (0.85 if view.lf_from_splice and lo_eff < view.f_min_hz else 0.95)
    note = f"Evaluated {lo_eff:.0f}-{hi:.0f} Hz."
    if lo_eff > lo:
        note += f" Below {lo_eff:.0f} Hz is not valid with this gate."
    return MetricResult(
        "flatness_sigma", sigma, "dB",
        linear_score(sigma, cfg["sigma_excellent_db"], cfg["sigma_poor_db"]), conf,
        "sigma = std of the 1/6-oct smoothed response (dB) on a log-f grid", note,
        {"band_hz": (lo_eff, hi), "mean_level_db": float(np.mean(view.l6[mask]))},
    )


# ------------------------------- extension ---------------------------------- #
def _crossing(freqs: FloatArray, level: FloatArray, threshold: float, start_hz: float,
              direction: int) -> tuple[float, bool]:
    """First frequency moving away from ``start_hz`` (direction -1 = down,
    +1 = up) where ``level`` falls below ``threshold``. Returns
    ``(freq, bounded)``; ``bounded`` is True when the edge of the grid is hit."""
    i0 = int(np.argmin(np.abs(freqs - start_hz)))
    idx = range(i0, -1, -1) if direction < 0 else range(i0, len(freqs))
    prev = i0
    for i in idx:
        if level[i] < threshold:
            a, b = level[prev], level[i]
            frac = 0.0 if a == b else (a - threshold) / (a - b)
            lf = math.log10(freqs[prev]) + frac * (math.log10(freqs[i]) - math.log10(freqs[prev]))
            return 10.0**lf, False
        prev = i
    edge = freqs[0] if direction < 0 else freqs[-1]
    return float(edge), True


def extension_metrics(view: ResponseView, cfg: dict[str, Any]) -> list[MetricResult]:
    lo, hi = cfg["reference_band_hz"]
    ref_mask = _band(view.freqs, lo, hi)
    ref = float(np.mean(view.bass_l3[ref_mask]))
    ref_hi = float(np.mean(view.l3[ref_mask]))
    out: list[MetricResult] = []
    bass_note = ("near-field splice" if view.lf_from_splice else
                 "gated response" if view.bass_confidence >= 0.9 else
                 "room-affected long window (low confidence)")
    for drop, key in ((3.0, "f3"), (6.0, "f6")):
        f, bounded = _crossing(view.freqs, view.bass_l3, ref - drop, lo, -1)
        s = log_score(max(f, 1.0), cfg[f"bass_{key}_best_hz"], cfg[f"bass_{key}_worst_hz"])
        out.append(MetricResult(
            f"bass_{key}", f, "Hz", s, view.bass_confidence,
            f"lowest f where L >= mean(300 Hz-10 kHz) - {drop:g} dB",
            f"Source: {bass_note}." + (" Below the measured range." if bounded else ""),
            {"bounded": bounded, "reference_db": ref}))
    for drop, key in ((3.0, "f3"), (6.0, "f6")):
        f, bounded = _crossing(view.freqs, view.l3, ref_hi - drop, hi, +1)
        s = log_score(f, cfg[f"treble_{key}_best_hz"], cfg[f"treble_{key}_worst_hz"])
        out.append(MetricResult(
            f"treble_{key}", f, "Hz", s, 0.8,
            f"highest f where L >= mean(300 Hz-10 kHz) - {drop:g} dB",
            "Mic calibration accuracy degrades above ~10 kHz." + (" Above 20 kHz." if bounded else ""),
            {"bounded": bounded, "reference_db": ref_hi}))
    return out


def extension_score(metrics: list[MetricResult], cfg: dict[str, Any]) -> tuple[float, float]:
    by = {m.name: m for m in metrics}
    bass = 0.5 * (by["bass_f3"].score or 0.0) + 0.5 * (by["bass_f6"].score or 0.0)
    treble = 0.5 * (by["treble_f3"].score or 0.0) + 0.5 * (by["treble_f6"].score or 0.0)
    wb, wt = cfg["bass_weight"], cfg["treble_weight"]
    score = (wb * bass + wt * treble) / (wb + wt)
    conf = (wb * by["bass_f3"].confidence + wt * by["treble_f3"].confidence) / (wb + wt)
    return score, conf


# ------------------------------- resonances --------------------------------- #
def detect_peaks(view: ResponseView, cfg: dict[str, Any]) -> list[Peak]:
    lo, hi = cfg["band_hz"]
    lo = max(lo, view.f_min_hz)
    mask = _band(view.freqs, lo, hi)
    f = view.freqs[mask]
    if len(f) < 16:
        return []
    dev = (view.l12 - view.l_base)[mask]
    ppo = _ppo(view.freqs)
    peaks, props = find_peaks(dev, prominence=cfg["prominence_ignore_db"],
                              distance=max(int(ppo / 6), 1))
    if len(peaks) == 0:
        return []
    widths = peak_widths(dev, peaks, rel_height=0.5)[0]
    p0, p1 = cfg["prominence_ignore_db"], cfg["prominence_severe_db"]
    out = []
    for i, w, prom in zip(peaks, widths, props["prominences"], strict=True):
        w_oct = max(float(w) / ppo, 1.0 / ppo)
        q = 2 ** (w_oct / 2) / (2**w_oct - 1)
        pen = cfg["max_penalty_per_peak"] * min(max((prom - p0) / (p1 - p0), 0.0), 1.0)
        out.append(Peak(float(f[i]), float(prom), float(q), w_oct, float(pen)))
    return out


def peaks_metric(view: ResponseView, cfg: dict[str, Any]) -> tuple[MetricResult, list[Peak]]:
    peaks = detect_peaks(view, cfg)
    total = min(sum(p.penalty for p in peaks), 100.0)
    worst = max((p.prominence_db for p in peaks), default=0.0)
    return MetricResult(
        "resonance_peaks", worst, "dB", 100.0 - total, 0.9,
        "score = 100 - sum_i 25*clip((P_i - 1.5)/(8 - 1.5), 0, 1); "
        "P = prominence of the 1/12-oct curve over the 1-oct baseline",
        f"{len(peaks)} peak(s) >= {cfg['prominence_ignore_db']:g} dB prominence. "
        "Q estimates are lower bounds (gate resolution).",
        {"n_peaks": len(peaks)},
    ), peaks


def decay_metric(csd: CSDResult, f_min_hz: float, cfg: dict[str, Any]) -> MetricResult:
    lo, hi = cfg["band_hz"]
    mask = _band(csd.freqs, max(lo, f_min_hz), min(hi, 10_000.0))
    if np.sum(mask) < 8:
        return MetricResult("ringing_excess", None, "dB", None, 0.0, "CSD excess ringing")
    ex = csd.excess_db[mask]
    rel = np.maximum(ex - np.median(ex), 0.0)
    value = float(np.percentile(rel, 90))
    conf = float(min(max(csd.span_s / 0.010, 0.3), 1.0))
    return MetricResult(
        "ringing_excess", value, "dB",
        linear_score(value, cfg["ringing_excess_best_db"], cfg["ringing_excess_poor_db"]), conf,
        "P90 over band of max(0, E(f) - median(E)); E = CSD decay shortfall at t_ref vs a "
        "smooth min-phase reference",
        f"Observation span {csd.span_s * 1e3:.1f} ms (t_ref {csd.t_ref_s * 1e3:.1f} ms): "
        "decay longer than the gate cannot be seen.",
    )


# ------------------------------- phase / GD --------------------------------- #
def gd_threshold_ms(table: list[list[float]], freqs: FloatArray) -> FloatArray:
    tf = np.log10([r[0] for r in table])
    tv = np.array([r[1] for r in table])
    return np.interp(np.log10(freqs), tf, tv)


def phase_metrics(ph: PhaseResult, f_min_hz: float, cfg: dict[str, Any]) -> list[MetricResult]:
    lo = max(f_min_hz, ph.band_hz[0])
    mask = _band(ph.freqs, lo, ph.band_hz[1])
    if np.sum(mask) < 8:
        return [MetricResult("excess_gd", None, "ms", None, 0.0, "")]
    thr = gd_threshold_ms(cfg["gd_threshold_ms"], ph.freqs[mask])
    exgd = np.abs(ph.excess_gd_s[mask]) * 1e3
    ratio = exgd / thr
    mean_exceed = float(np.mean(np.maximum(ratio - 1.0, 0.0)))
    i_max = int(np.argmax(ratio))
    m1 = MetricResult(
        "excess_gd", float(np.max(exgd)), "ms",
        100.0 * (1.0 - min(mean_exceed / cfg["gd_mean_excess_poor"], 1.0)), 0.8,
        "mean over band of max(0, |GD_excess(f)|/T(f) - 1); T = audibility curve (placeholder)",
        f"Worst ratio {ratio[i_max]:.2f} x threshold at {ph.freqs[mask][i_max]:.0f} Hz.",
        {"worst_freq_hz": float(ph.freqs[mask][i_max]), "mean_exceed": mean_exceed,
         "worst_ratio": float(ratio[i_max])},
    )
    rms = float(np.sqrt(np.nanmean(ph.excess_phase_deg[mask] ** 2)))
    m2 = MetricResult(
        "excess_phase_rms", rms, "deg",
        linear_score(rms, cfg["phase_rms_best_deg"], cfg["phase_rms_poor_deg"]), 0.7,
        "RMS of the excess phase (measured minus minimum-phase) after removing a linear phase",
        "A mild all-pass gives large phase swings but small group delay; weighted lower.",
    )
    return [m1, m2]


# ------------------------------- distortion --------------------------------- #
def level_wthd_db(d: DistortionResult, cfg: dict[str, Any]) -> tuple[float | None, float]:
    """Order-weighted THD (dB) and the noise-limited fraction for one level."""
    lo, hi = cfg["band_hz"]
    mask = _band(d.freqs, max(lo, d.valid_from_hz), hi)
    weights = {int(k): float(v) for k, v in cfg["harmonic_weights"].items()}
    if np.sum(mask) < 4:
        return None, 1.0
    acc = np.zeros(int(np.sum(mask)))
    for n in d.orders:
        r = 10.0 ** (d.harmonics_db[n][mask] / 20.0)
        acc += (weights.get(n, 1.0) * np.nan_to_num(r)) ** 2
    value = 10.0 * math.log10(max(float(np.mean(acc)), 1e-18))
    limited = float(np.mean(d.thd_db[mask] < d.noise_rel_db[mask] + 6.0))
    return value, limited


def distortion_metrics(dists: list[DistortionResult], cfg: dict[str, Any]) -> list[MetricResult]:
    out: list[MetricResult] = []
    ordered = sorted(dists, key=lambda d: d.level_dbfs)
    for d in ordered:
        value, limited = level_wthd_db(d, cfg)
        label = f"{d.spl_db:.0f} dB SPL" if d.spl_db is not None else f"{d.level_dbfs:g} dBFS"
        score = None if value is None else linear_score(value, cfg["wthd_best_db"], cfg["wthd_worst_db"])
        out.append(MetricResult(
            f"wthd @ {label}", value, "dB", score, 1.0 - 0.5 * limited,
            "10*log10(mean_f sum_n (w_n*H_n(n f)/H_1(f))^2), band-averaged; w_n from config",
            f"{limited * 100:.0f}% of the band is within 6 dB of the noise floor "
            "(values are then upper bounds).",
            {"level_dbfs": d.level_dbfs, "spl_db": d.spl_db, "noise_limited": limited}))
    return out


def combine_levels(metrics: list[MetricResult]) -> tuple[float | None, float]:
    """Mean of the per-level scores with weight = rank x confidence (higher
    level -> more weight; noise-limited levels count less)."""
    valid = [m for m in metrics if m.score is not None]
    if not valid:
        return None, 0.0
    rank = np.arange(1, len(valid) + 1, dtype=float)
    conf = np.array([m.confidence for m in valid])
    w = rank * np.maximum(conf, 1e-3)
    score = float(np.sum(w * np.array([m.score for m in valid])) / np.sum(w))
    c = float(np.sum(rank * conf) / np.sum(rank))
    if len(valid) == 1:
        c *= 0.8  # a single level cannot show level dependence
    return score, c


# ------------------------------- directivity -------------------------------- #
def directivity_metrics(dr: DirectivityResult, cfg: dict[str, Any]) -> list[MetricResult]:
    n = len(dr.angles_deg)
    conf = min(0.3 + 0.1 * n, 0.7)
    note = f"Horizontal-only, {n} angles (CTA-2034 needs 70 positions)."
    out = []
    if not math.isnan(dr.di_residual_db):
        out.append(MetricResult(
            "di_residual", dr.di_residual_db, "dB",
            linear_score(dr.di_residual_db, cfg["di_residual_best_db"], cfg["di_residual_poor_db"]),
            conf,
            "RMS deviation of DI(f) = L_on - 10log10(mean_angles 10^(L/10)) from a line vs log f",
            note))
    if not math.isnan(dr.irregularity_db):
        out.append(MetricResult(
            "offaxis_irregularity", dr.irregularity_db, "dB",
            linear_score(dr.irregularity_db, cfg["irregularity_best_db"], cfg["irregularity_poor_db"]),
            conf,
            "mean over angles (<= 60 deg) of RMS[(L_off - L_on) - its 1-octave moving average]",
            note))
    return out
