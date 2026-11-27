# AcoustiScore, David García (DavertBlaze), Medellín, Colombia, 2024
"""Gated frequency response (calibrated, phase referenced to the direct peak)."""

from __future__ import annotations

import numpy as np

from ..datatypes import FloatArray, FrequencyResponse, ImpulseResponse
from .calibration import MicCalibration
from .windowing import GateResult, extract_segment, make_window

DEFAULT_NFFT = 1 << 17


def segment_spectrum(
    seg: FloatArray,
    fs: int,
    n_pre: int,
    nfft: int = DEFAULT_NFFT,
    cal: MicCalibration | None = None,
) -> FrequencyResponse:
    """FFT of a windowed segment whose direct peak sits at index ``n_pre``.

    The result is multiplied by ``exp(+j 2 pi f n_pre / fs)`` so that the phase
    is referenced to the direct arrival, and divided by the microphone
    response when ``cal`` is given.
    """
    freqs = np.fft.rfftfreq(nfft, 1.0 / fs)
    h = np.fft.rfft(seg, nfft) * np.exp(2j * np.pi * freqs * n_pre / fs)
    if cal is not None:
        h = h * cal.correction(freqs)
    return FrequencyResponse(freqs, h, fs)


def gated_response(
    ir: ImpulseResponse,
    gate: GateResult,
    cal: MicCalibration | None = None,
    nfft: int = DEFAULT_NFFT,
) -> FrequencyResponse:
    seg = extract_segment(ir.data, ir.direct_index, gate.n_pre, gate.window)
    return segment_spectrum(seg, ir.fs, gate.n_pre, nfft, cal)


def long_window_response(
    ir: ImpulseResponse,
    window_ms: float,
    cal: MicCalibration | None = None,
    nfft: int = DEFAULT_NFFT,
    pre_ms: float = 1.0,
) -> FrequencyResponse:
    """Room-affected ("in-room") response from a long window (low confidence
    at low frequencies; used only as a fallback for bass extension)."""
    n_pre = max(int(pre_ms * 1e-3 * ir.fs), 2)
    n_post = int(window_ms * 1e-3 * ir.fs)
    window = make_window(n_pre, n_post, 0.2)
    seg = extract_segment(ir.data, ir.direct_index, n_pre, window)
    return segment_spectrum(seg, ir.fs, n_pre, nfft, cal)
