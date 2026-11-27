# AcoustiScore, David García (DavertBlaze), Medellín, Colombia, 2024
"""Virtual loudspeaker: a Hammerstein system with known ground truth.

Signal path (all linear blocks are specified analytically, so tests can
compare recovered quantities against exact values)::

    x --> G (1st-order low-pass, "excursion" pre-filter)
      --> polynomial nonlinearity  y = x + a2 x^2 + a3 x^3 + a4 x^4 + a5 x^5
      --> H' = H / G   (so that the *linear* response is exactly H)
      --> off-axis gain --> room --> mic

Because the nonlinearity sees the signal after ``G``, distortion is highest at
low frequencies and falls with frequency, as in a real cone driver.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from ..dsp import biquad_sos, sos_response
from ..datatypes import ComplexArray, FloatArray


@dataclass(frozen=True)
class Section:
    """One biquad of the linear response (RBJ cookbook)."""

    kind: str  # lowpass | highpass | peak | allpass | lowshelf | highshelf
    f0: float
    q: float = 0.7071
    gain_db: float = 0.0


def sections_to_sos(sections: tuple[Section, ...], fs: float) -> FloatArray:
    if not sections:
        return np.zeros((0, 6))
    return np.vstack([biquad_sos(s.kind, s.f0, s.q, s.gain_db, fs) for s in sections])


@dataclass(frozen=True)
class SpeakerModel:
    """Parameters of a virtual loudspeaker (see module docstring)."""

    name: str
    sections: tuple[Section, ...]
    sensitivity_db: float = 108.0  # SPL at the mic for unit-RMS digital input, 0 dB gain
    distance_m: float = 1.0
    nonlin: tuple[float, float, float, float] = (0.0, 0.0, 0.0, 0.0)  # a2..a5
    excursion_corner_hz: float = 300.0
    beam_db_at_60deg: float = 6.0  # extra HF loss at 60 deg when f == beam_freq_hz
    beam_freq_hz: float = 6000.0
    lobe_freq_hz: float | None = None  # crossover lobing dip off-axis
    lobe_depth_db: float = 0.0

    # ----- linear ground truth ------------------------------------------- #
    def linear_response(self, freqs: FloatArray, fs_sim: float) -> ComplexArray:
        """Complex linear response H(f) of the speaker (no delay, no gain)."""
        return sos_response(sections_to_sos(self.sections, fs_sim), freqs, fs_sim)

    def pre_filter(self, freqs: FloatArray) -> ComplexArray:
        """First-order low-pass G(f) applied before the nonlinearity."""
        return 1.0 / (1.0 + 1j * np.asarray(freqs) / self.excursion_corner_hz)

    def post_response(self, freqs: FloatArray, fs_sim: float) -> ComplexArray:
        return self.linear_response(freqs, fs_sim) / self.pre_filter(freqs)

    def directivity_gain(self, freqs: FloatArray, angle_deg: float) -> FloatArray:
        """Smooth zero-phase off-axis gain (linear). 1.0 on axis."""
        th = (angle_deg / 60.0) ** 2
        if th == 0.0:
            return np.ones(len(freqs))
        f = np.maximum(np.asarray(freqs, dtype=np.float64), 1.0)
        db = -self.beam_db_at_60deg * (f / self.beam_freq_hz) ** 2 * th
        if self.lobe_freq_hz:
            db -= self.lobe_depth_db * th * np.exp(-0.5 * (np.log2(f / self.lobe_freq_hz) / 0.35) ** 2)
        return 10.0 ** (np.maximum(db, -30.0) / 20.0)

    # ----- nonlinear ground truth ---------------------------------------- #
    def harmonic_amplitudes(self, amp_in: float, max_order: int = 5) -> dict[int, float]:
        """Exact amplitude of each harmonic of ``y = poly(amp_in*sin(t))``."""
        n = 64
        x = amp_in * np.sin(2.0 * math.pi * np.arange(n) / n)
        y = x.copy()
        for k, a in zip(range(2, 6), self.nonlin, strict=True):
            y += a * x**k
        spec = np.abs(np.fft.rfft(y)) * 2.0 / n
        return {k: float(spec[k]) for k in range(1, max_order + 1)}

    def expected_harmonic_ratio(
        self, f_exc: float, level_dbfs: float, order: int, fs_sim: float
    ) -> float:
        """Closed-form amplitude ratio H_n(n f) / H_1(f) for a sweep of peak
        level ``level_dbfs`` (linear ratio, speaker only: no room, no mic)."""
        f = np.array([f_exc, order * f_exc])
        g_in = abs(self.pre_filter(f[:1])[0])
        amps = self.harmonic_amplitudes(10.0 ** (level_dbfs / 20.0) * g_in)
        post = np.abs(self.post_response(f, fs_sim))
        return float(amps[order] * post[1] / (amps[1] * post[0]))
