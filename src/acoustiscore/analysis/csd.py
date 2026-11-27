# AcoustiScore, David García (DavertBlaze), Medellín, Colombia, 2024
"""Cumulative spectral decay (waterfall) and excess-ringing metric.

The CSD can only observe decay *inside* the reflection-free window, so slow
resonances longer than the gate are invisible (a documented limitation).

To separate real resonant ringing from decay that is merely a consequence of
limited frequency resolution, the measured CSD is compared with the CSD of a
*reference minimum-phase system* having the same 1/3-octave-smoothed
magnitude and the same window. The difference ("excess ringing") is what the
score uses.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from ..datatypes import FloatArray
from ..dsp import fractional_octave_smooth, minimum_phase_spectrum


@dataclass
class CSDResult:
    freqs: FloatArray  # log grid
    times_s: FloatArray  # slice start times after the direct peak
    level_db: FloatArray  # (n_times, n_freqs), re the t=0 slice at each frequency
    base_db: FloatArray  # t=0 slice spectrum, 0 dB at its maximum (for plotting)
    ref_level_db: FloatArray  # same for the smooth reference system
    excess_db: FloatArray  # (n_freqs,) extra decay shortfall at t_ref (>0 = rings more)
    t_ref_s: float
    span_s: float


def _csd_levels(
    seg: FloatArray,
    fs: int,
    n_pre: int,
    starts: list[int],
    f_grid: FloatArray,
    nfft: int,
    fraction: float,
    taper_n: int,
    fade_n: int,
) -> FloatArray:
    freqs = np.fft.rfftfreq(nfft, 1.0 / fs)
    out = np.zeros((len(starts), len(f_grid)))
    end_win = np.ones(len(seg))
    end_win[-taper_n:] = 0.5 * (1.0 + np.cos(np.pi * (np.arange(taper_n) + 1) / taper_n))
    for k, s in enumerate(starts):
        piece = np.zeros(len(seg))
        body = seg[s:] * end_win[s:]
        if s > 0:  # short fade-in to soften the abrupt slice start
            m = max(min(fade_n, len(body) // 2), 2)
            body[:m] *= 0.5 * (1.0 - np.cos(np.pi * np.arange(m) / m))
        piece[s:] = body
        p = np.abs(np.fft.rfft(piece, nfft)) ** 2
        out[k] = 10.0 * np.log10(
            np.maximum(fractional_octave_smooth(freqs, p, fraction, f_grid), 1e-24)
        )
    floor = float(np.max(out[0])) - 80.0  # decay deeper than 80 dB is noise/zero: clip
    return np.maximum(out, floor)


def compute_csd(
    seg_raw: FloatArray,
    fs: int,
    n_pre: int,
    f_grid: FloatArray,
    n_slices: int = 12,
    fraction: float = 6.0,
    nfft: int = 1 << 15,
    t_ref_max_s: float = 0.006,
    rise_s: float = 0.001,
) -> CSDResult:
    """CSD of an *unwindowed* segment (direct peak at ``n_pre``).

    ``seg_raw`` must already be limited to the reflection-free time span;
    its last 20% is tapered here.
    """
    n_total = len(seg_raw)
    span = n_total - n_pre
    taper_n = max(int(0.2 * span), 4)
    fade_n = max(int(rise_s * fs), 2)  # slice 'rise time': tames start-edge leakage
    rise = 0.5 * (1.0 - np.cos(np.pi * np.arange(n_pre) / max(n_pre, 1)))
    seg = seg_raw.copy()
    seg[:n_pre] *= rise
    step = max(int(0.8 * span / n_slices), 1)
    starts = [n_pre + k * step for k in range(n_slices)]
    starts[0] = 0  # first slice includes the pre-peak part

    # Reference: min-phase system with identical smoothed magnitude.
    freqs = np.fft.rfftfreq(nfft, 1.0 / fs)
    h = np.fft.rfft(seg, nfft)
    mag_s = np.sqrt(fractional_octave_smooth(freqs, np.abs(h) ** 2, 3.0, freqs))
    ref_ir = np.fft.irfft(minimum_phase_spectrum(mag_s), nfft)[: n_total - n_pre]
    ref = np.zeros(n_total)
    ref[n_pre : n_pre + len(ref_ir)] = ref_ir[: n_total - n_pre]
    ref *= np.concatenate([rise, np.ones(n_total - n_pre)])

    lv_abs = _csd_levels(seg, fs, n_pre, starts, f_grid, nfft, fraction, taper_n, fade_n)
    ref_abs = _csd_levels(ref, fs, n_pre, starts, f_grid, nfft, fraction, taper_n, fade_n)
    base = lv_abs[0] - float(np.max(lv_abs[0]))
    lv = lv_abs - lv_abs[0]
    ref_lv = ref_abs - ref_abs[0]
    times = np.array([(s - n_pre) / fs for s in starts])
    times[0] = 0.0
    t_target = min(0.5 * span / fs, t_ref_max_s)
    k_ref = int(np.argmin(np.abs(times - t_target)))
    excess = lv[k_ref] - ref_lv[k_ref]
    return CSDResult(f_grid, times, lv, base, ref_lv, excess, float(times[k_ref]), span / fs)
