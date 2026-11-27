# AcoustiScore, David García (DavertBlaze), Medellín, Colombia, 2024
"""Harmonic distortion separation from a single log sweep (Farina).

After deconvolution, the n-th harmonic impulse response sits ``L*ln(n)``
seconds before the linear one. Windowing it and taking the FFT gives
``H_n(f_out)``, the n-th harmonic level *at output frequency* ``f_out``; the
distortion at excitation frequency ``f`` is therefore

    THD_n(f) = |H_n(n*f)| / |H_1(f)|          (amplitude ratio)

Limitations (also in docs/limitations.md):
* harmonic windows suffer the same room contamination as the linear one, and
  low-frequency harmonics need long windows: results are valid for
  ``f >= f_min`` of the gate;
* harmonics above ``f_end`` are not excited by the sweep, so ``n*f <= f_end``;
* THD+N from a sweep is only an *approximation* (noise measured idle).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np
from scipy.signal import hilbert, welch

from ..datatypes import FloatArray, ImpulseResponse
from ..dsp import fractional_octave_smooth
from .calibration import MicCalibration
from .spectrum import DEFAULT_NFFT
from .windowing import GateResult, extract_segment


@dataclass
class DistortionResult:
    level_dbfs: float
    freqs: FloatArray  # excitation-frequency log grid
    fundamental_db: FloatArray  # |H1| (gain, dB)
    harmonics_db: dict[int, FloatArray]  # THD_n, dB re fundamental (nan = invalid)
    thd_db: FloatArray  # sqrt(sum_n THD_n^2), over valid harmonics
    thdn_db: FloatArray  # approximate THD+N
    noise_rel_db: FloatArray  # idle noise in a 1/3-oct band re fundamental
    valid_from_hz: float
    orders: tuple[int, ...]
    spl_db: float | None = None  # sine-equivalent SPL at 1 kHz (if calibrated)
    meta: dict[str, float] = field(default_factory=dict)


def estimate_noise_psd(noise: FloatArray, fs: int) -> tuple[FloatArray, FloatArray]:
    """One-sided PSD (digital units^2/Hz) of an idle recording (Welch)."""
    f, p = welch(noise - np.mean(noise), fs=fs, nperseg=min(16384, len(noise)))
    return f, p


def harmonic_distortion(
    ir: ImpulseResponse,
    gate: GateResult,
    f_grid: FloatArray,
    cal: MicCalibration | None = None,
    noise_psd: tuple[FloatArray, FloatArray] | None = None,
    orders: tuple[int, ...] = (2, 3, 4, 5),
    fraction: float = 6.0,
    spl_offset_db: float | None = None,
    nfft: int = DEFAULT_NFFT,
) -> DistortionResult:
    """THD per harmonic, total THD and approximate THD+N on ``f_grid``."""
    spec, fs = ir.spec, ir.fs
    # Even harmonics of a sine come out of the deconvolution rotated by 90 deg (cos
    # instead of sin). A rotated impulse response is no longer compact (its tails
    # decay as 1/t) and a short gate would truncate them. For every harmonic we
    # therefore evaluate both the data and its Hilbert transform and keep the
    # version that concentrates more energy inside the window (the compact one).
    # The magnitude spectrum of a pure 90-degree rotation is unchanged.
    rotated = np.imag(hilbert(ir.data))
    freqs_pos = np.fft.rfftfreq(nfft, 1.0 / fs)
    corr = cal.correction(freqs_pos) if cal is not None else None

    def spectrum_at(center: int, allow_rotation: bool = True) -> tuple[FloatArray, FloatArray]:
        cands = [extract_segment(ir.data, center, gate.n_pre, gate.window)]
        if allow_rotation:
            cands.append(extract_segment(rotated, center, gate.n_pre, gate.window))
        seg = max(cands, key=lambda c: float(np.sum(c * c)))
        h = np.fft.rfft(seg, nfft)
        if corr is not None:
            h = h * corr
        return freqs_pos, np.abs(h) ** 2

    freqs, p1 = spectrum_at(ir.direct_index, allow_rotation=False)
    fund_p = fractional_octave_smooth(freqs, p1, fraction, f_grid)
    fund_db = 10.0 * np.log10(np.maximum(fund_p, 1e-24))

    limit = 0.98 * spec.f_end
    harm: dict[int, FloatArray] = {}
    harm_lin: list[FloatArray] = []
    for n in orders:
        center = ir.direct_index - int(round(fs * spec.sweep_rate * math.log(n)))
        _, pn = spectrum_at(center)
        out_f = n * f_grid
        pn_s = fractional_octave_smooth(freqs, pn, fraction, np.minimum(out_f, freqs[-1]))
        ratio = np.sqrt(pn_s / np.maximum(fund_p, 1e-24))
        ratio = np.where(out_f <= limit, ratio, np.nan)
        harm[n] = 20.0 * np.log10(np.maximum(ratio, 1e-9))
        harm_lin.append(ratio)
    stacked = np.vstack(harm_lin)
    thd = np.sqrt(np.nansum(stacked**2, axis=0))
    all_nan = np.all(np.isnan(stacked), axis=0)
    thd = np.where(all_nan, np.nan, thd)

    # Approximate THD+N: idle noise (1/3-octave band) relative to the fundamental.
    amp_rms = spec.amplitude / math.sqrt(2.0)
    if noise_psd is not None:
        nf, npsd = noise_psd
        bw = f_grid * (2 ** (1 / 6) - 2 ** (-1 / 6))
        n_rms = np.sqrt(np.interp(f_grid, nf, npsd) * bw)
        sig_rms = amp_rms * np.sqrt(np.maximum(fund_p, 1e-24))
        noise_rel = n_rms / sig_rms
    else:
        noise_rel = np.zeros(len(f_grid))
    thdn = np.sqrt(np.nan_to_num(thd) ** 2 + noise_rel**2)
    thdn = np.where(all_nan, np.nan, thdn)

    spl = None
    if spl_offset_db is not None:
        g1k = float(np.interp(1000.0, f_grid, fund_db))
        spl = 20 * math.log10(amp_rms) + g1k + spl_offset_db
    return DistortionResult(
        level_dbfs=spec.level_dbfs,
        freqs=f_grid,
        fundamental_db=fund_db,
        harmonics_db=harm,
        thd_db=20.0 * np.log10(np.maximum(thd, 1e-9)),
        thdn_db=20.0 * np.log10(np.maximum(thdn, 1e-9)),
        noise_rel_db=20.0 * np.log10(np.maximum(noise_rel, 1e-9)),
        valid_from_hz=gate.f_min_hz,
        orders=orders,
        spl_db=spl,
    )
