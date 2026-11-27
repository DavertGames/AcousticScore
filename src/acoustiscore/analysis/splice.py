# AcoustiScore, David García (DavertBlaze), Medellín, Colombia, 2024
"""Near-field / gated far-field splice for low-frequency extension.

The gated far-field response is trustworthy only above ``f_min``; a
near-field measurement (mic ~5 cm from the woofer) is room independent below
roughly ``0.5*c/(2*pi*a)`` (a = piston radius). We level-match the near-field
curve to the far-field curve in an overlap band and cross-fade.

Limitations: a single near-field measurement ignores the contribution of
ports/passive radiators (they must be summed separately with correct
weights) and the baffle step; the result is an *estimate* of the bass
response, not a replacement for anechoic data.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from ..datatypes import FloatArray


@dataclass
class SpliceResult:
    freqs: FloatArray
    level_db: FloatArray
    f_splice_hz: float
    level_offset_db: float
    overlap_band_hz: tuple[float, float]


def splice_nearfield(
    freqs: FloatArray,
    far_db: FloatArray,
    near_db: FloatArray,
    f_min_far_hz: float,
    f_max_near_hz: float = 500.0,
) -> SpliceResult:
    """Combine ``near_db`` (below the splice) with ``far_db`` (above)."""
    lo = f_min_far_hz * 1.15
    hi = max(min(f_max_near_hz, 2.0 * f_min_far_hz), lo * 1.3)
    band = (freqs >= lo) & (freqs <= hi)
    if not np.any(band):
        raise ValueError("no overlap band between near-field and far-field data")
    offset = float(np.mean(far_db[band] - near_db[band]))
    f_s = float(np.sqrt(lo * hi))
    # Cross-fade over +/- 1/3 octave around the splice frequency (log-f weight).
    x = np.clip(np.log2(freqs / f_s) / (2.0 / 3.0) + 0.5, 0.0, 1.0)
    w_far = 0.5 - 0.5 * np.cos(np.pi * x)
    level = (1.0 - w_far) * (near_db + offset) + w_far * far_db
    return SpliceResult(freqs, level, f_s, offset, (lo, hi))
