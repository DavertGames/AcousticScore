# AcoustiScore, David García (DavertBlaze), Medellín, Colombia, 2024
"""Small, well-tested DSP helpers shared across the package."""

from __future__ import annotations

import math

import numpy as np
from scipy import signal as sps
from scipy.integrate import cumulative_trapezoid

from .datatypes import ComplexArray, FloatArray

SPEED_OF_SOUND_20C = 343.2  # m/s at 20 degC


def speed_of_sound(temp_c: float = 20.0) -> float:
    """Speed of sound in dry air (m/s), ideal-gas approximation."""
    return 331.3 * math.sqrt(1.0 + temp_c / 273.15)


def next_pow2(n: int) -> int:
    """Smallest power of two >= n."""
    return 1 << max(0, int(n - 1).bit_length())


def db20(x: FloatArray | float, floor: float = 1e-12) -> FloatArray:
    """Amplitude to dB with a floor to avoid -inf."""
    return 20.0 * np.log10(np.maximum(np.abs(x), floor))


def log_grid(f_lo: float, f_hi: float, ppo: int = 48) -> FloatArray:
    """Log-spaced frequency grid with ``ppo`` points per octave."""
    n = int(round(ppo * math.log2(f_hi / f_lo))) + 1
    return f_lo * 2.0 ** (np.arange(n) / ppo)


def fractional_octave_smooth(
    freqs: FloatArray, power: FloatArray, fraction: float, out_freqs: FloatArray
) -> FloatArray:
    """Rectangular 1/``fraction``-octave smoothing in the *power* domain.

    The power spectrum on an (ascending, usually linear) grid is integrated
    over ``[f / 2**(1/2N), f * 2**(1/2N)]`` around every output frequency using
    a cumulative trapezoid integral, so the result is exact for any input grid
    and costs O(N) regardless of the smoothing width.
    """
    freqs = np.asarray(freqs, dtype=np.float64)
    power = np.asarray(power, dtype=np.float64)
    cum = cumulative_trapezoid(power, freqs, initial=0.0)
    half = 2.0 ** (1.0 / (2.0 * fraction))
    lo = np.clip(out_freqs / half, freqs[0], freqs[-1])
    hi = np.clip(out_freqs * half, freqs[0], freqs[-1])
    width = hi - lo
    num = np.interp(hi, freqs, cum) - np.interp(lo, freqs, cum)
    fallback = np.interp(out_freqs, freqs, power)
    safe = width > 1e-9
    return np.where(safe, num / np.where(safe, width, 1.0), fallback)


def smooth_db(
    freqs: FloatArray, mag: FloatArray, fraction: float, out_freqs: FloatArray
) -> FloatArray:
    """Fractional-octave smoothed magnitude in dB (power averaging)."""
    p = fractional_octave_smooth(freqs, np.abs(mag) ** 2, fraction, out_freqs)
    return 10.0 * np.log10(np.maximum(p, 1e-24))


# --------------------------------------------------------------------------- #
# Biquads (RBJ Audio EQ Cookbook) – used by the simulator and by EQ what-ifs. #
# --------------------------------------------------------------------------- #
def biquad_sos(kind: str, f0: float, q: float, gain_db: float, fs: float) -> FloatArray:
    """Return a 1x6 SOS row for an RBJ biquad.

    ``kind`` is one of ``lowpass, highpass, peak, allpass, lowshelf, highshelf``.
    """
    w0 = 2.0 * math.pi * f0 / fs
    cw, sw = math.cos(w0), math.sin(w0)
    alpha = sw / (2.0 * q)
    a_lin = 10.0 ** (gain_db / 40.0)
    if kind == "lowpass":
        b = [(1 - cw) / 2, 1 - cw, (1 - cw) / 2]
        a = [1 + alpha, -2 * cw, 1 - alpha]
    elif kind == "highpass":
        b = [(1 + cw) / 2, -(1 + cw), (1 + cw) / 2]
        a = [1 + alpha, -2 * cw, 1 - alpha]
    elif kind == "peak":
        b = [1 + alpha * a_lin, -2 * cw, 1 - alpha * a_lin]
        a = [1 + alpha / a_lin, -2 * cw, 1 - alpha / a_lin]
    elif kind == "allpass":
        b = [1 - alpha, -2 * cw, 1 + alpha]
        a = [1 + alpha, -2 * cw, 1 - alpha]
    elif kind in ("lowshelf", "highshelf"):
        sq = 2.0 * math.sqrt(a_lin) * alpha
        if kind == "lowshelf":
            b = [
                a_lin * ((a_lin + 1) - (a_lin - 1) * cw + sq),
                2 * a_lin * ((a_lin - 1) - (a_lin + 1) * cw),
                a_lin * ((a_lin + 1) - (a_lin - 1) * cw - sq),
            ]
            a = [
                (a_lin + 1) + (a_lin - 1) * cw + sq,
                -2 * ((a_lin - 1) + (a_lin + 1) * cw),
                (a_lin + 1) + (a_lin - 1) * cw - sq,
            ]
        else:
            b = [
                a_lin * ((a_lin + 1) + (a_lin - 1) * cw + sq),
                -2 * a_lin * ((a_lin - 1) + (a_lin + 1) * cw),
                a_lin * ((a_lin + 1) + (a_lin - 1) * cw - sq),
            ]
            a = [
                (a_lin + 1) - (a_lin - 1) * cw + sq,
                2 * ((a_lin - 1) - (a_lin + 1) * cw),
                (a_lin + 1) - (a_lin - 1) * cw - sq,
            ]
    else:
        raise ValueError(f"unknown biquad kind: {kind!r}")
    b_arr = np.asarray(b) / a[0]
    a_arr = np.asarray(a) / a[0]
    return np.concatenate([b_arr, a_arr])[None, :]


def sos_response(sos: FloatArray, freqs: FloatArray, fs: float) -> ComplexArray:
    """Complex response of an SOS cascade at arbitrary frequencies (Hz)."""
    if sos.shape[0] == 0:
        return np.ones(len(freqs), dtype=np.complex128)
    _, h = sps.sosfreqz(sos, worN=np.asarray(freqs, dtype=np.float64), fs=fs)
    return np.asarray(h, dtype=np.complex128)


def a_weighting_db(freqs: FloatArray) -> FloatArray:
    """A-weighting curve in dB (IEC 61672-1 analytic expression)."""
    f2 = np.maximum(np.asarray(freqs, dtype=np.float64), 1e-3) ** 2
    num = 12194.0**2 * f2**2
    den = (
        (f2 + 20.6**2)
        * np.sqrt((f2 + 107.7**2) * (f2 + 737.9**2))
        * (f2 + 12194.0**2)
    )
    return 20.0 * np.log10(num / den) + 2.0


# --------------------------------------------------------------------------- #
# Minimum phase and group delay.                                              #
# --------------------------------------------------------------------------- #
def minimum_phase_spectrum(mag: FloatArray, floor_db: float = -80.0) -> ComplexArray:
    """Minimum-phase spectrum with the given magnitude (rFFT grid), via the
    real cepstrum (Oppenheim & Schafer). ``mag`` has ``n/2+1`` bins."""
    n = 2 * (len(mag) - 1)
    floor = float(np.max(mag)) * 10.0 ** (floor_db / 20.0)
    cep = np.fft.irfft(np.log(np.maximum(mag, floor)), n)
    fold = np.zeros(n)
    fold[0] = cep[0]
    fold[1 : n // 2] = 2.0 * cep[1 : n // 2]
    fold[n // 2] = cep[n // 2]
    return np.exp(np.fft.rfft(fold))


def group_delay_samples(h: FloatArray, nfft: int) -> FloatArray:
    """Group delay in samples of an FIR ``h`` on the rFFT grid of size ``nfft``
    using GD = Re{FFT(n h[n]) / FFT(h[n])} (no phase unwrapping needed)."""
    n = np.arange(len(h), dtype=np.float64)
    big_h = np.fft.rfft(h, nfft)
    big_hn = np.fft.rfft(n * h, nfft)
    ok = np.abs(big_h) > 1e-9 * np.max(np.abs(big_h))
    gd = np.zeros(len(big_h))
    gd[ok] = np.real(big_hn[ok] / big_h[ok])
    return gd
