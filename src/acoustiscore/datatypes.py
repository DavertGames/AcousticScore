# AcoustiScore, David García (DavertBlaze), Medellín, Colombia, 2024
"""Core data types shared by every stage of the pipeline."""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field
from typing import Any

import numpy as np
from numpy.typing import NDArray

FloatArray = NDArray[np.float64]
ComplexArray = NDArray[np.complex128]


@dataclass(frozen=True)
class SweepSpec:
    """Specification of a logarithmic (Farina) sine sweep.

    With ``synchronized=True`` the sweep rate ``L`` is rounded so that
    ``f_start * L`` is an integer. This makes the phase of every harmonic
    impulse response identical to that of the linear one (Novak et al., 2015),
    so harmonic impulse responses stay compact in time and can be windowed
    cleanly. The effective duration therefore differs slightly from
    ``duration_s``; always use :attr:`effective_duration_s`.
    """

    fs: int = 48_000
    f_start: float = 20.0
    f_end: float = 20_000.0
    duration_s: float = 6.0
    fade_in_s: float = 0.05
    fade_out_s: float = 0.005
    level_dbfs: float = -20.0
    pre_silence_s: float = 0.3
    post_silence_s: float = 0.8
    synchronized: bool = True

    @property
    def log_ratio(self) -> float:
        """ln(f_end / f_start)."""
        return math.log(self.f_end / self.f_start)

    @property
    def sweep_rate(self) -> float:
        """Farina's constant ``L`` in seconds (time per e-fold of frequency)."""
        nominal = self.duration_s / self.log_ratio
        if not self.synchronized:
            return nominal
        return max(1, round(self.f_start * nominal)) / self.f_start

    @property
    def effective_duration_s(self) -> float:
        return self.sweep_rate * self.log_ratio

    @property
    def n_sweep(self) -> int:
        return int(round(self.effective_duration_s * self.fs))

    @property
    def n_pre(self) -> int:
        return int(round(self.pre_silence_s * self.fs))

    @property
    def n_post(self) -> int:
        return int(round(self.post_silence_s * self.fs))

    @property
    def n_total(self) -> int:
        return self.n_pre + self.n_sweep + self.n_post

    @property
    def amplitude(self) -> float:
        """Peak amplitude in full-scale units (1.0 = 0 dBFS)."""
        return 10.0 ** (self.level_dbfs / 20.0)

    def with_level(self, level_dbfs: float) -> SweepSpec:
        return SweepSpec(**{**asdict(self), "level_dbfs": float(level_dbfs)})

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> SweepSpec:
        return cls(**data)


@dataclass
class Recording:
    """Result of one synchronized play/record pass."""

    mic: FloatArray
    fs: int
    spec: SweepSpec
    loopback: FloatArray | None = None
    angle_deg: float = 0.0
    nearfield: bool = False
    label: str = ""

    @property
    def level_dbfs(self) -> float:
        return self.spec.level_dbfs


@dataclass
class FrequencyResponse:
    """Complex frequency response on a linear (rFFT) grid."""

    freqs: FloatArray
    h: ComplexArray
    fs: int

    @property
    def mag(self) -> FloatArray:
        return np.abs(self.h)

    @property
    def mag_db(self) -> FloatArray:
        return 20.0 * np.log10(np.maximum(np.abs(self.h), 1e-12))


@dataclass
class ImpulseResponse:
    """Deconvolved impulse response (linear IR at ``zero_index`` and later,
    harmonic impulse responses at negative lags)."""

    data: FloatArray
    fs: int
    zero_index: int
    direct_index: int
    spec: SweepSpec
    loopback_latency_s: float | None = None
    meta: dict[str, Any] = field(default_factory=dict)

    @property
    def arrival_s(self) -> float:
        """Time between the stimulus start and the direct arrival (incl. latency)."""
        return (self.direct_index - self.zero_index) / self.fs

    @property
    def propagation_s(self) -> float:
        """Acoustic time of flight; only valid when a loopback channel exists."""
        if self.loopback_latency_s is None:
            return float("nan")
        return self.arrival_s - self.loopback_latency_s
