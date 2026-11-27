# AcoustiScore, David García (DavertBlaze), Medellín, Colombia, 2024
"""Matplotlib figures returned as PNG bytes (object-oriented API, no pyplot,
so it is safe to call from any thread and needs no display)."""

from __future__ import annotations

import io
from typing import Any

import numpy as np
from matplotlib.figure import Figure
from matplotlib.ticker import FuncFormatter

from ..analysis.pipeline import AnalysisResult
from ..analysis.windowing import make_window
from ..datatypes import ComplexArray, FloatArray
from ..scoring.aggregate import ScoreCard
from ..scoring.metrics import gd_threshold_ms

BLUE, ORANGE, GREEN, RED, GREY, PURPLE = "#2563eb", "#ea580c", "#16a34a", "#dc2626", "#6b7280", "#7c3aed"
DPI = 110


def _png(fig: Figure) -> bytes:
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=DPI)
    return buf.getvalue()


def _fmt_hz(ax, axis: str = "x") -> None:
    fmt = FuncFormatter(lambda v, _p: f"{v / 1000:g}k" if v >= 1000 else f"{v:g}")
    (ax.xaxis if axis == "x" else ax.yaxis).set_major_formatter(fmt)


def _logx(ax, lo: float = 20.0, hi: float = 20_000.0) -> None:
    ax.set_xscale("log")
    ax.set_xlim(lo, hi)
    ax.set_xticks([20, 50, 100, 200, 500, 1000, 2000, 5000, 10000, 20000])
    _fmt_hz(ax)
    ax.grid(True, which="both", alpha=0.25)
    ax.set_xlabel("Frequency (Hz)")


def _fig(w: float = 8.6, h: float = 4.2) -> Figure:
    return Figure(figsize=(w, h), layout="constrained")


def plot_response(a: AnalysisResult) -> bytes:
    fig = _fig()
    ax = fig.subplots()
    unit = "dB SPL" if a.spl_calibrated else "dB re full-scale gain"
    dense = a.fr_freqs > 15
    ax.semilogx(a.fr_freqs[dense], a.fr_db_raw[dense], color=GREY, lw=0.5, alpha=0.5,
                label="Gated response (raw)")
    valid = a.freqs >= a.gate.f_min_hz
    ax.semilogx(a.freqs[valid], a.l6[valid], color=BLUE, lw=1.8, label="1/6-oct smoothed (gated)")
    ax.semilogx(a.freqs[~valid], a.l6[~valid], color=BLUE, lw=1.0, ls="--", alpha=0.4,
                label="gated, below valid range")
    if a.splice6 is not None:
        sel = a.freqs <= a.gate.f_min_hz * 1.3
        ax.semilogx(a.freqs[sel], a.splice6.level_db[sel], color=ORANGE, lw=1.8,
                    label="Near-field splice (bass)")
    else:
        sel = a.freqs <= a.gate.f_min_hz * 1.3
        ax.semilogx(a.freqs[sel], a.l_long3[sel], color=ORANGE, lw=1.4, ls="--",
                    label="In-room long window (low confidence)")
    ax.axvspan(20, a.gate.f_min_hz, color=RED, alpha=0.07)
    ax.axvline(a.gate.f_min_hz, color=RED, lw=1, ls=":")
    mask = (a.freqs >= 300) & (a.freqs <= 10_000)
    ref = float(np.mean(a.scoring_l6[mask]))
    ax.axhline(ref, color=GREEN, lw=0.8, ls="--")
    ax.axhspan(ref - 3, ref + 3, color=GREEN, alpha=0.06)
    lo = ref - 30
    ax.set_ylim(lo, ref + 12)
    ax.text(a.gate.f_min_hz * 1.03, lo + 1.5,
            f"f_min = {a.gate.f_min_hz:.0f} Hz (gate {a.gate.t_gate_s * 1e3:.1f} ms)",
            color=RED, fontsize=8)
    _logx(ax)
    ax.set_ylabel(f"Level ({unit})")
    ax.set_title("On-axis frequency response (shaded: below the gate's valid range)")
    ax.legend(loc="lower right", fontsize=8)
    return _png(fig)


def plot_phase(a: AnalysisResult, cfg: dict[str, Any]) -> bytes:
    fig = _fig(8.6, 5.2)
    ax1, ax2 = fig.subplots(2, 1, sharex=True)
    p = a.phase
    sel = (p.freqs >= 100) & (p.freqs <= 16_000)
    thr = gd_threshold_ms(cfg["categories"]["phase_gd"]["gd_threshold_ms"], p.freqs)
    ax1.semilogx(p.freqs[sel], p.total_gd_s[sel] * 1e3, color=GREY, lw=1.2, label="Total group delay")
    ax1.semilogx(p.freqs[sel], p.excess_gd_s[sel] * 1e3, color=BLUE, lw=1.8, label="Excess group delay")
    ax1.semilogx(p.freqs[sel], thr[sel], color=RED, lw=1, ls="--", label="Audibility curve (placeholder)")
    ax1.semilogx(p.freqs[sel], -thr[sel], color=RED, lw=1, ls="--")
    ax1.axvline(a.gate.f_min_hz, color=RED, lw=1, ls=":")
    ax1.set_ylabel("Delay (ms)")
    ax1.set_title("Group delay and excess phase (valid above f_min)")
    ax1.legend(fontsize=8, loc="upper right")
    ax1.grid(True, which="both", alpha=0.25)
    ax2.semilogx(p.freqs[sel], p.excess_phase_deg[sel], color=PURPLE, lw=1.6)
    ax2.axvline(a.gate.f_min_hz, color=RED, lw=1, ls=":")
    ax2.set_ylabel("Excess phase (deg)")
    _logx(ax2, 100, 16_000)
    return _png(fig)


def plot_distortion(a: AnalysisResult) -> bytes:
    fig = _fig(8.6, 4.4)
    ax1, ax2 = fig.subplots(1, 2, sharey=True)
    dists = sorted(a.distortion, key=lambda d: d.level_dbfs)
    top = dists[-1]
    colors = {2: BLUE, 3: ORANGE, 4: GREEN, 5: PURPLE}
    for n in top.orders:
        ax1.semilogx(top.freqs, top.harmonics_db[n], color=colors.get(n, GREY), lw=1.4, label=f"H{n}")
    lab = f"{top.spl_db:.0f} dB SPL" if top.spl_db is not None else f"{top.level_dbfs:g} dBFS"
    ax1.set_title(f"Harmonics at {lab}")
    ax1.set_ylabel("dB re fundamental")
    ax1.set_ylim(-100, -10)
    ax1.legend(fontsize=8, ncols=2)
    palette = ["#93c5fd", "#3b82f6", "#1e3a8a", "#0f172a"]
    for i, d in enumerate(dists):
        lab = f"{d.spl_db:.0f} dB SPL" if d.spl_db is not None else f"{d.level_dbfs:g} dBFS"
        col = palette[min(i + max(0, 3 - len(dists)), len(palette) - 1)]
        ax2.semilogx(d.freqs, d.thd_db, color=col, lw=1.5, label=f"THD {lab}")
    ax2.semilogx(top.freqs, top.thdn_db, color=RED, lw=1, ls="--", label="THD+N (approx., top level)")
    ax2.set_title("Total THD (H2-H5) vs level")
    ax2.legend(fontsize=7, loc="lower left")
    for ax in (ax1, ax2):
        ax.axvspan(50, a.gate.f_min_hz, color=RED, alpha=0.07)
        ax.axvline(a.gate.f_min_hz, color=RED, lw=1, ls=":")
        _logx(ax, 50, 10_000)
        ax.set_xticks([50, 100, 200, 500, 1000, 2000, 5000, 10000])
        _fmt_hz(ax)
    return _png(fig)


def plot_waterfall(a: AnalysisResult) -> bytes:
    fig = _fig(8.6, 4.8)
    ax = fig.subplots()
    c = a.csd
    sel = (c.freqs >= max(100.0, a.gate.f_min_hz * 0.6)) & (c.freqs <= 16_000)
    step = 6.0  # dB offset between slices
    n = len(c.times_s)
    for k in range(n - 1, -1, -1):
        y = np.maximum(c.base_db[sel] + c.level_db[k][sel], -70.0) - k * step
        shade = 0.2 + 0.7 * k / max(n - 1, 1)
        ax.plot(c.freqs[sel], y, color=(0.1, 0.3 + 0.3 * shade, 0.85 * (1 - shade) + 0.1), lw=1.0)
        ax.text(c.freqs[sel][-1] * 1.02, y[-1], f"{c.times_s[k] * 1e3:.1f} ms", fontsize=6, va="center")
    ax.set_xscale("log")
    ax.set_xlim(max(100.0, a.gate.f_min_hz * 0.6), 20_000)
    ax.set_xticks([200, 500, 1000, 2000, 5000, 10000])
    _fmt_hz(ax)
    ax.set_yticks([])
    ax.set_xlabel("Frequency (Hz)")
    ax.set_title(f"Waterfall / CSD (observable span {c.span_s * 1e3:.1f} ms: slower decay is not visible)")
    ax.grid(True, axis="x", alpha=0.25)
    return _png(fig)


def plot_ir(a: AnalysisResult) -> bytes:
    fig = _fig(8.6, 3.4)
    ax = fig.subplots()
    ax.plot(a.ir_t_ms, a.ir_raw, color=GREY, lw=0.9, label="Impulse response (ungated segment)")
    ax.plot(a.ir_t_ms, a.ir_windowed, color=BLUE, lw=1.3, label="After gating")
    ax2 = ax.twinx()
    w = make_window(a.gate.n_pre, a.gate.n_post, a.config.gate.taper_fraction)
    ax2.fill_between(a.ir_t_ms[: len(w)], 0, w, color=ORANGE, alpha=0.12, label="Gate window")
    ax2.set_ylim(0, 1.6)
    ax2.set_yticks([])
    if a.gate.reflection_s is not None:
        ax.axvline(a.gate.reflection_s * 1e3, color=RED, ls=":", lw=1)
        ax.text(a.gate.reflection_s * 1e3, ax.get_ylim()[1] * 0.85, " first reflection",
                color=RED, fontsize=8)
    ax.set_xlabel("Time after direct arrival (ms)")
    ax.set_ylabel("Amplitude")
    ax.set_title(f"Impulse response and gate ({a.gate.method})")
    ax.legend(fontsize=8, loc="upper right")
    ax.grid(True, alpha=0.25)
    return _png(fig)


def plot_scores(card: ScoreCard) -> bytes:
    fig = _fig(8.6, 3.6)
    ax = fig.subplots()
    cats = [c for c in card.categories.values() if c.available]
    names = [f"{c.label}\n(weight {c.effective_weight * 100:.0f}%)" for c in cats][::-1]
    vals = [c.score or 0.0 for c in cats][::-1]
    cols = [GREEN if v >= 85 else ORANGE if v >= 60 else RED for v in vals]
    ax.barh(names, vals, color=cols)
    for i, v in enumerate(vals):
        ax.text(min(v + 1.5, 92), i, f"{v:.0f}", va="center", fontsize=9)
    ax.axvline(card.total, color=BLUE, lw=1.5, ls="--")
    ax.text(card.total, len(vals) - 0.4, f" total {card.total:.0f}", color=BLUE, fontsize=9)
    ax.set_xlim(0, 100)
    ax.set_xlabel("Category score (0-100)")
    ax.set_title("Score by category")
    return _png(fig)


def plot_directivity(a: AnalysisResult) -> bytes | None:
    d = a.directivity
    if d is None:
        return None
    fig = _fig(8.6, 4.0)
    ax = fig.subplots()
    cmap = np.linspace(0.1, 0.9, len(d.angles_deg))
    for i, ang in enumerate(d.angles_deg):
        ax.semilogx(d.freqs, d.relative_db[i], lw=1.4, color=(0.1 + 0.8 * cmap[i], 0.3, 0.9 - 0.8 * cmap[i]),
                    label=f"{ang:g} deg")
    ax.set_ylim(-20, 4)
    ax.axvline(a.gate.f_min_hz, color=RED, lw=1, ls=":")
    _logx(ax, 200, 20_000)
    ax.set_ylabel("dB re on-axis")
    ax.set_title("Horizontal off-axis response (gated, 1/6 oct)")
    ax.legend(fontsize=8, ncols=2)
    return _png(fig)


def plot_impedance(freqs: FloatArray, z: ComplexArray, title: str = "Electrical impedance") -> bytes:
    fig = _fig(8.6, 3.8)
    ax = fig.subplots()
    ax.semilogx(freqs, np.abs(z), color=BLUE, lw=1.6, label="|Z|")
    ax2 = ax.twinx()
    ax2.semilogx(freqs, np.degrees(np.angle(z)), color=ORANGE, lw=1.0, label="phase")
    ax.set_ylabel("Ohm")
    ax2.set_ylabel("deg")
    ax.set_title(title)
    _logx(ax, 10, 20_000)
    return _png(fig)
