# AcoustiScore, David García (DavertBlaze), Medellín, Colombia, 2024
"""Phase, group delay and *excess* group delay.

Total group delay is dominated by minimum-phase behaviour (a high-pass
roll-off produces large delay by itself) and is therefore a poor quality
indicator. We split the measured phase into a minimum-phase part, rebuilt
from the magnitude via the cepstrum, and an *excess* part. The excess part
isolates crossover misalignment, driver offsets and all-pass behaviour.

If the microphone is minimum phase, its (magnitude-only) calibration cancels
in the excess phase, so these quantities are computed from the *uncalibrated*
gated segment.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from ..datatypes import FloatArray
from ..dsp import fractional_octave_smooth, group_delay_samples, minimum_phase_spectrum


@dataclass
class PhaseResult:
    freqs: FloatArray  # log grid
    total_gd_s: FloatArray  # energy-weighted, smoothed (informative)
    excess_gd_s: FloatArray  # smoothed, constant delay removed
    excess_phase_deg: FloatArray  # residual after removing a linear phase
    band_hz: tuple[float, float]
    linear_delay_s: float
    rms_excess_phase_deg: float


def analyze_phase(
    seg: FloatArray,
    fs: int,
    n_pre: int,
    f_grid: FloatArray,
    band_hz: tuple[float, float],
    nfft: int = 1 << 16,
    fraction: float = 6.0,
) -> PhaseResult:
    """Excess phase / group delay of a windowed IR segment (direct peak at
    index ``n_pre``)."""
    freqs = np.fft.rfftfreq(nfft, 1.0 / fs)
    h = np.fft.rfft(seg, nfft) * np.exp(2j * np.pi * freqs * n_pre / fs)
    mag = np.abs(h)
    h_min = minimum_phase_spectrum(mag)
    h_min_ir = np.fft.irfft(h_min, nfft)

    gd_meas = group_delay_samples(seg, nfft) - n_pre
    gd_min = group_delay_samples(h_min_ir, nfft)
    gd_excess = (gd_meas - gd_min) / fs

    w = mag**2
    w_s = fractional_octave_smooth(freqs, w, fraction, f_grid)
    safe = np.maximum(w_s, 1e-30)
    total = fractional_octave_smooth(freqs, gd_meas / fs * w, fraction, f_grid) / safe
    excess = fractional_octave_smooth(freqs, gd_excess * w, fraction, f_grid) / safe

    in_band = (f_grid >= band_hz[0]) & (f_grid <= band_hz[1])
    linear_delay = float(np.median(excess[in_band])) if np.any(in_band) else 0.0
    excess = excess - linear_delay

    # Excess phase: unwrapped phase of H / H_min, linear trend removed.
    dense = (freqs >= band_hz[0]) & (freqs <= band_hz[1])
    ratio_phase = np.unwrap(np.angle(h[dense] * np.conj(h_min[dense])))
    wt = np.sqrt(w[dense]) + 1e-30
    coef = np.polyfit(freqs[dense], ratio_phase, 1, w=wt)
    resid = ratio_phase - np.polyval(coef, freqs[dense])
    resid_full = np.zeros(len(freqs))
    resid_full[dense] = resid
    wd = np.zeros(len(freqs))
    wd[dense] = w[dense]
    num = fractional_octave_smooth(freqs, resid_full * wd, 12.0, f_grid)
    den = np.maximum(fractional_octave_smooth(freqs, wd, 12.0, f_grid), 1e-30)
    resid_deg = np.rad2deg(num / den)
    resid_deg = np.where(in_band, resid_deg, np.nan)
    rms = float(np.sqrt(np.nanmean(resid_deg**2))) if np.any(in_band) else float("nan")
    return PhaseResult(f_grid, total, excess, resid_deg, band_hz, linear_delay, rms)
