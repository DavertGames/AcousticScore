# AcoustiScore, David García (DavertBlaze), Medellín, Colombia, 2024
"""Applicability of Sean Olive's (Harman) loudspeaker preference model.

The model is a multiple regression of a *perceived-quality* score on
objective terms: narrow-band deviation of the on-axis (NBD_ON) and predicted
in-room (NBD_PIR) responses, low-frequency extension (LFX) and smoothness of
the predicted in-room response (SM_PIR) (S. Olive, AES Convs. 116, 2004,
preprints 6113/6190 - verify before citing).

This module deliberately does **not** embed the regression coefficients: they
were not available for verification when this tool was written, and quoting
numbers from memory would violate the project's rule against invented
standards. It (1) computes what *can* be computed from the available data,
(2) states what cannot and why, and (3) offers
:func:`preference_from_terms` so a user can plug in verified coefficients.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

from ..analysis.pipeline import AnalysisResult
from ..datatypes import FloatArray
from ..dsp import log_grid, smooth_db


@dataclass
class OliveTerm:
    name: str
    status: str  # "computable" | "partial" | "not computable"
    value: float | None
    requirement: str
    note: str


@dataclass
class OliveAssessment:
    terms: list[OliveTerm]
    verdict: str
    preference_estimate: float | None = None
    caveats: list[str] = field(default_factory=list)


def narrow_band_deviation(
    freqs: FloatArray, level_db: FloatArray, f_lo: float, f_hi: float, band_oct: float = 0.5
) -> tuple[float, int]:
    """Mean over 1/2-octave bands of the mean absolute deviation (dB) of the
    (already smoothed) response from its band mean. Returns ``(nbd, n_bands)``."""
    edges = f_lo * 2.0 ** (band_oct * np.arange(0, int(math.log2(f_hi / f_lo) / band_oct) + 1))
    devs = []
    for a, b in zip(edges[:-1], edges[1:], strict=True):
        m = (freqs >= a) & (freqs < b)
        if np.sum(m) >= 3:
            devs.append(float(np.mean(np.abs(level_db[m] - np.mean(level_db[m])))))
    return (float(np.mean(devs)) if devs else float("nan")), len(devs)


def assess_olive(a: AnalysisResult) -> OliveAssessment:
    """Report which terms of the preference model are available."""
    fine = log_grid(20.0, 20_000.0, 96)
    l20 = smooth_db(a.fr_freqs, 10.0 ** (a.fr_db_raw / 20.0), 20.0, fine)
    lo = max(100.0, a.gate.f_min_hz)
    nbd, n_bands = narrow_band_deviation(fine, l20, lo, 12_000.0)
    truncated = lo > 100.0
    terms = [
        OliveTerm(
            "NBD_ON", "partial" if truncated else "computable", nbd,
            "Gated on-axis response, 100 Hz-12 kHz, 1/20-oct smoothing",
            f"Computed over {lo:.0f}-12000 Hz ({n_bands} half-octave bands)."
            + (f" Band truncated below {lo:.0f} Hz by the gate: not directly comparable "
               "to published values." if truncated else ""),
        ),
        OliveTerm(
            "NBD_PIR", "not computable", None,
            "Predicted in-room response (CTA-2034-A weighted average of listening window, "
            "early reflections and sound power: ~70 measurements)",
            "Horizontal-only angles allow a rough approximation of a few spinorama curves; "
            "the resulting error is unknown. See docs/olive.md for how to quantify it.",
        ),
        OliveTerm(
            "LFX", "not computable", None,
            "Low-frequency extension of the predicted in-room response",
            "We estimate extension from the on-axis (near-field spliced) response in the "
            "'extension' category; this is NOT Olive's LFX.",
        ),
        OliveTerm(
            "SM_PIR", "not computable", None,
            "Smoothness (linear-regression fit) of the predicted in-room response",
            "Requires PIR.",
        ),
    ]
    return OliveAssessment(
        terms=terms,
        verdict="Preference estimate: N/A (requires NBD_PIR, LFX and SM_PIR; "
        "only NBD_ON is available).",
        caveats=[
            "The model was trained on anechoic data of mostly conventional hi-fi speakers; "
            "no validity is claimed for small portable or Bluetooth speakers.",
            "Objective measurement (this tool's score) and predicted preference are different "
            "things and are never merged into one number.",
        ],
    )


def preference_from_terms(
    terms: dict[str, float], coefficients: dict[str, float], intercept: float
) -> float:
    """Linear model ``intercept + sum(coef_k * term_k)`` with *user supplied,
    verified* coefficients. Raises if a required term is missing."""
    missing = [k for k in coefficients if k not in terms]
    if missing:
        raise ValueError(f"missing model terms: {', '.join(missing)}")
    return intercept + sum(c * terms[k] for k, c in coefficients.items())
