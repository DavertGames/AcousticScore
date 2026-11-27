# AcoustiScore, David García (DavertBlaze), Medellín, Colombia, 2024
"""Validation helpers: repeatability and the interface (loopback) distortion floor.

See docs/validation.md for the full calibration and validation procedure.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

import numpy as np

from .analysis.distortion import harmonic_distortion
from .analysis.impulse import deconvolve
from .analysis.pipeline import analyze_session
from .analysis.windowing import GateConfig, make_gate
from .config import AnalysisConfig
from .datatypes import FloatArray, Recording
from .dsp import log_grid
from .session import Session


@dataclass
class RepeatabilityResult:
    freqs: FloatArray
    std_db: FloatArray  # std across repeats at each frequency
    band_hz: tuple[float, float]
    mean_std_db: float
    max_std_db: float
    n_repeats: int


def repeatability(sessions: list[Session], config: AnalysisConfig | None = None) -> RepeatabilityResult:
    """Standard deviation (dB) of the 1/6-oct response across repeated runs of
    the *same* setup. Re-position the mic between runs to include placement error."""
    if len(sessions) < 2:
        raise ValueError("need at least two sessions")
    results = [analyze_session(s, config) for s in sessions]
    grid = results[0].freqs
    # Compare shapes: remove each run's mean level so a gain change is not "variation".
    f_min = max(r.gate.f_min_hz for r in results)
    band = (max(100.0, f_min), 10_000.0)
    mask = (grid >= band[0]) & (grid <= band[1])
    curves = np.vstack([r.l6 - np.mean(r.l6[mask]) for r in results])
    std = np.std(curves, axis=0, ddof=1)
    return RepeatabilityResult(
        grid, std, band, float(np.mean(std[mask])), float(np.max(std[mask])), len(sessions)
    )


@dataclass
class InterfaceFloor:
    """Distortion of the electrical loopback path (DAC -> ADC)."""

    freqs: FloatArray
    thd_db: FloatArray
    worst_db: float
    level_dbfs: float


def loopback_distortion_floor(rec: Recording, config: AnalysisConfig | None = None) -> InterfaceFloor:
    """THD of the loopback channel of ``rec``: a lower bound for the measurable
    distortion of the whole chain (use a short cable, never an amplifier output)."""
    if rec.loopback is None:
        raise ValueError("recording has no loopback channel")
    cfg = config or AnalysisConfig()
    pseudo = replace(rec, mic=rec.loopback, loopback=None)
    ir = deconvolve(pseudo)
    gate = make_gate(ir, GateConfig(mode="fixed", fixed_ms=20.0))
    grid = log_grid(cfg.grid_f_lo, cfg.grid_f_hi, 24)
    d = harmonic_distortion(ir, gate, grid, orders=cfg.harmonic_orders, nfft=1 << 16)
    band = (grid >= 100.0) & (grid <= 4000.0)
    return InterfaceFloor(grid, d.thd_db, float(np.nanmax(d.thd_db[band])), rec.level_dbfs)
