# AcoustiScore, David García (DavertBlaze), Medellín, Colombia, 2024
"""Farina logarithmic sine sweep and inverse filter.

Reference: A. Farina, "Simultaneous measurement of impulse response and
distortion with a swept-sine technique", 108th AES Convention, 2000.

    x(t) = sin( 2*pi*f1*L * (exp(t/L) - 1) ),   L = T / ln(f2/f1)

The n-th harmonic of the response appears ``L*ln(n)`` seconds *before* the
linear impulse response after deconvolution.
"""

from __future__ import annotations

import math

import numpy as np

from ..dsp import next_pow2
from ..datatypes import FloatArray, SweepSpec


def _fade_window(n: int, n_in: int, n_out: int) -> FloatArray:
    """Raised-cosine fade-in/fade-out window of length ``n``."""
    w = np.ones(n)
    if n_in > 1:
        w[:n_in] = 0.5 * (1.0 - np.cos(np.pi * np.arange(n_in) / n_in))
    if n_out > 1:
        w[-n_out:] = 0.5 * (1.0 + np.cos(np.pi * np.arange(n_out) / n_out))
    return w


def generate_sweep(spec: SweepSpec) -> FloatArray:
    """Unit-amplitude faded exponential sweep (length ``spec.n_sweep``)."""
    n = spec.n_sweep
    t = np.arange(n) / spec.fs
    big_l = spec.sweep_rate
    phase = 2.0 * math.pi * spec.f_start * big_l * (np.exp(t / big_l) - 1.0)
    window = _fade_window(n, int(spec.fade_in_s * spec.fs), int(spec.fade_out_s * spec.fs))
    return np.sin(phase) * window


def inverse_filter(spec: SweepSpec) -> FloatArray:
    """Farina inverse filter: time-reversed sweep with a -6 dB/octave envelope.

    The scale is chosen so that ``sweep (*) inverse`` has unit magnitude in the
    200 Hz - 2 kHz band, i.e. deconvolving a unity-gain system gives a
    band-limited unit impulse (flat spectrum of 0 dB).
    """
    sweep = generate_sweep(spec)
    n = len(sweep)
    t = np.arange(n) / spec.fs
    inv = sweep[::-1] * np.exp(-t / spec.sweep_rate)
    nfft = next_pow2(2 * n)
    freqs = np.fft.rfftfreq(nfft, 1.0 / spec.fs)
    prod = np.abs(np.fft.rfft(sweep, nfft) * np.fft.rfft(inv, nfft))
    band = (freqs > 200.0) & (freqs < 2000.0)
    return inv / float(np.median(prod[band]))


def build_stimulus(spec: SweepSpec) -> FloatArray:
    """Playback signal: silence + scaled sweep + silence (length ``n_total``)."""
    out = np.zeros(spec.n_total)
    out[spec.n_pre : spec.n_pre + spec.n_sweep] = spec.amplitude * generate_sweep(spec)
    return out


def instantaneous_frequency(spec: SweepSpec) -> tuple[FloatArray, FloatArray]:
    """Return ``(t, f_inst)`` of the sweep."""
    t = np.arange(spec.n_sweep) / spec.fs
    return t, spec.f_start * np.exp(t / spec.sweep_rate)


def harmonic_delay_s(spec: SweepSpec, order: int) -> float:
    """Time by which the ``order``-th harmonic IR precedes the linear IR."""
    return spec.sweep_rate * math.log(order)
