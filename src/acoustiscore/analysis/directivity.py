# AcoustiScore, David García (DavertBlaze), Medellín, Colombia, 2024
"""Directivity from multi-angle (horizontal) gated measurements.

With horizontal angles only we can estimate a *horizontal* directivity index
(on-axis vs. energy average of the measured angles) and how smooth it is.
This is not CTA-2034 (which needs 70 measurements); see docs/olive.md.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from scipy.ndimage import uniform_filter1d

from ..datatypes import FloatArray


@dataclass
class DirectivityResult:
    freqs: FloatArray  # log grid
    angles_deg: list[float]
    levels_db: FloatArray  # (n_angles, n_freqs), absolute (smoothed)
    relative_db: FloatArray  # (n_angles, n_freqs), re on-axis
    di_db: FloatArray  # on-axis minus power average of all angles
    di_residual_db: float  # RMS residual of DI vs a straight line in log f
    irregularity_db: float  # off-axis curves vs their 1-octave smooth version (RMS)
    band_hz: tuple[float, float]


def analyze_directivity(
    freqs: FloatArray,
    angles_deg: list[float],
    levels_db: FloatArray,
    band_hz: tuple[float, float],
) -> DirectivityResult:
    """``levels_db`` has one row per angle; angle 0 must be present."""
    if 0.0 not in angles_deg:
        raise ValueError("on-axis (0 deg) measurement is required")
    on = angles_deg.index(0.0)
    rel = levels_db - levels_db[on]
    # Use both sides symmetric assumption: weight each |angle| equally.
    power = np.mean(10.0 ** (levels_db / 10.0), axis=0)
    di = levels_db[on] - 10.0 * np.log10(np.maximum(power, 1e-30))
    band = (freqs >= band_hz[0]) & (freqs <= band_hz[1])
    if np.sum(band) >= 4:
        x = np.log10(freqs[band])
        coef = np.polyfit(x, di[band], 1)
        resid = float(np.sqrt(np.mean((di[band] - np.polyval(coef, x)) ** 2)))
    else:
        resid = float("nan")
    # Off-axis irregularity: lobing dips/peaks that a smooth beaming roll-off lacks.
    ppo = 1.0 / np.log2(freqs[1] / freqs[0])
    smooth = uniform_filter1d(rel, size=max(int(ppo), 1), mode="nearest", axis=1)
    off = [i for i, a in enumerate(angles_deg) if a != 0.0 and abs(a) <= 60.0]
    if off and np.any(band):
        irr = float(np.mean([np.sqrt(np.mean((rel[i] - smooth[i])[band] ** 2)) for i in off]))
    else:
        irr = float("nan")
    return DirectivityResult(freqs, list(angles_deg), levels_db, rel, di, resid, irr, band_hz)
