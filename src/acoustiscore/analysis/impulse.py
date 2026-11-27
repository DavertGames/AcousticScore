# AcoustiScore, David García (DavertBlaze), Medellín, Colombia, 2024
"""Impulse response by deconvolution with the Farina inverse filter."""

from __future__ import annotations

import math
from functools import lru_cache

import numpy as np
from scipy.signal import fftconvolve

from ..signals import inverse_filter
from ..datatypes import FloatArray, ImpulseResponse, Recording, SweepSpec

MAX_DELAY_S = 0.25  # search window for the direct arrival (latency + flight)


@lru_cache(maxsize=4)
def _inverse(spec_key: SweepSpec) -> FloatArray:
    return inverse_filter(spec_key)


def _peak_lag(ir: FloatArray, zero: int, fs: int, max_delay_s: float) -> int:
    seg = ir[zero : zero + int(max_delay_s * fs)]
    return int(np.argmax(np.abs(seg)))


def deconvolve(rec: Recording, max_delay_s: float = MAX_DELAY_S) -> ImpulseResponse:
    """Deconvolve ``rec`` into an :class:`ImpulseResponse`.

    The result is normalised so that a unity-gain system gives a unit
    spectrum (the sweep amplitude is divided out). Harmonic impulse responses
    sit at negative lags ``-L*ln(n)`` relative to ``zero_index``.
    """
    spec = rec.spec
    inv = _inverse(spec.with_level(0.0))
    full = fftconvolve(rec.mic, inv) / spec.amplitude
    zero = len(inv) - 1 + spec.n_pre

    latency: float | None = None
    if rec.loopback is not None:
        loop_ir = fftconvolve(rec.loopback, inv) / spec.amplitude
        latency = _peak_lag(loop_ir, zero, rec.fs, max_delay_s) / rec.fs

    direct = zero + _peak_lag(full, zero, rec.fs, max_delay_s)
    pre_keep = int((spec.sweep_rate * math.log(8.0) + 0.02) * rec.fs)
    start = max(0, zero - pre_keep)
    end = min(len(full), zero + spec.n_post)
    data = full[start:end]

    tail = data[int(len(data) - 0.12 * spec.n_post) :]
    noise_rms = float(np.sqrt(np.mean(tail**2))) if len(tail) else 0.0
    peak = float(abs(full[direct]))
    ir_snr = 20.0 * math.log10(max(peak, 1e-12) / max(noise_rms, 1e-12))
    return ImpulseResponse(
        data=data,
        fs=rec.fs,
        zero_index=zero - start,
        direct_index=direct - start,
        spec=spec,
        loopback_latency_s=latency,
        meta={"ir_snr_db": ir_snr, "angle_deg": rec.angle_deg, "nearfield": rec.nearfield},
    )
