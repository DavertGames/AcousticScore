# AcoustiScore, David García (DavertBlaze), Medellín, Colombia, 2024
"""Time gating: remove room reflections and report the minimum valid frequency.

Design decision (see docs/design_decisions.md): the gate ends just before the
first detected reflection. Its length ``T`` limits the low-frequency
resolution; as a rule of thumb the response is trustworthy above
``f_min = fmin_factor / T``. This is an approximation (the window shape
changes the exact number); below ``f_min`` data are masked, never silently
trusted.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.ndimage import uniform_filter1d
from scipy.signal import find_peaks, hilbert

from ..config import GateConfig
from ..datatypes import FloatArray, ImpulseResponse


@dataclass(frozen=True)
class GateResult:
    fs: int
    n_pre: int
    n_post: int
    window: FloatArray
    t_gate_s: float
    f_min_hz: float
    reflection_s: float | None
    method: str


def make_window(n_pre: int, n_post: int, taper_fraction: float) -> FloatArray:
    """Rising half-cosine over ``n_pre`` samples, flat, falling half-cosine
    over the last ``taper_fraction`` of ``n_post``."""
    rise = 0.5 * (1.0 - np.cos(np.pi * np.arange(n_pre) / max(n_pre, 1)))
    n_taper = max(int(n_post * taper_fraction), 2)
    flat = np.ones(n_post - n_taper)
    fall = 0.5 * (1.0 + np.cos(np.pi * (np.arange(n_taper) + 1) / n_taper))
    return np.concatenate([rise, flat, fall])


def detect_first_reflection(
    ir: ImpulseResponse, cfg: GateConfig
) -> float | None:
    """Time (s, relative to the direct arrival) of the first reflection, or
    ``None``. Uses the smoothed Hilbert envelope in dB re the direct sound."""
    fs = ir.fs
    n = int((cfg.max_ms + 8.0) * 1e-3 * fs)
    seg = ir.data[ir.direct_index : ir.direct_index + n]
    if len(seg) < int(3e-3 * fs):
        return None
    env = np.abs(hilbert(seg))
    env = uniform_filter1d(env, max(int(0.2e-3 * fs), 1))
    ref = float(np.max(env[: max(int(0.3e-3 * fs), 2)]))
    if ref <= 0:
        return None
    env_db = 20.0 * np.log10(np.maximum(env / ref, 1e-9))
    start = int(cfg.min_gap_ms * 1e-3 * fs)
    peaks, _ = find_peaks(
        env_db[start:], height=cfg.reflection_threshold_db, prominence=3.0
    )
    if len(peaks) == 0:
        return None
    return float((start + peaks[0]) / fs)


def make_gate(ir: ImpulseResponse, cfg: GateConfig | None = None) -> GateResult:
    """Build the gate for ``ir`` according to ``cfg``."""
    c = cfg or GateConfig()
    refl = detect_first_reflection(ir, c) if c.mode == "auto" else None
    if c.mode == "fixed":
        t_gate, method = c.fixed_ms / 1e3, f"fixed {c.fixed_ms:g} ms"
    elif refl is not None:
        t_gate = min(max(refl - c.reflection_guard_ms / 1e3, c.min_ms / 1e3), c.max_ms / 1e3)
        method = f"first reflection at {refl * 1e3:.2f} ms"
    else:
        t_gate = c.max_ms / 1e3
        method = f"no reflection above {c.reflection_threshold_db:g} dB: using max {c.max_ms:g} ms"
    n_pre = max(int(c.pre_ms * 1e-3 * ir.fs), 2)
    n_post = max(int(t_gate * ir.fs), 8)
    return GateResult(
        fs=ir.fs,
        n_pre=n_pre,
        n_post=n_post,
        window=make_window(n_pre, n_post, c.taper_fraction),
        t_gate_s=t_gate,
        f_min_hz=c.fmin_factor / t_gate,
        reflection_s=refl,
        method=method,
    )


def extract_segment(data: FloatArray, center: int, n_pre: int, window: FloatArray) -> FloatArray:
    """Window ``data`` around ``center`` (zero padded at the borders)."""
    start = center - n_pre
    seg = np.zeros(len(window), dtype=data.dtype)
    lo, hi = max(start, 0), min(start + len(window), len(data))
    if hi > lo:
        seg[lo - start : hi - start] = data[lo:hi]
    return seg * window
