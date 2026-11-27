# AcoustiScore, David García (DavertBlaze), Medellín, Colombia, 2024
"""Simple, reproducible room model: discrete reflections + diffuse tail."""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from ..dsp import SPEED_OF_SOUND_20C
from ..datatypes import ComplexArray


def floor_bounce(
    distance_m: float, h_speaker_m: float, h_mic_m: float, rho: float = 0.8
) -> tuple[float, float]:
    """Image-source floor reflection: ``(extra_delay_ms, gain_db)`` vs direct."""
    direct = math.hypot(distance_m, h_speaker_m - h_mic_m)
    reflected = math.hypot(distance_m, h_speaker_m + h_mic_m)
    extra_ms = (reflected - direct) / SPEED_OF_SOUND_20C * 1e3
    return extra_ms, 20.0 * math.log10(rho * direct / reflected)


@dataclass(frozen=True)
class RoomModel:
    """Reflections are ``(extra_delay_ms, gain_db)`` relative to the direct
    sound. The diffuse tail is exponentially decaying noise whose *energy*
    relative to the direct sound is ``diffuse_db``."""

    reflections: tuple[tuple[float, float], ...] = ()
    rt60_s: float = 0.0
    diffuse_db: float = -25.0
    diffuse_start_ms: float = 15.0

    @property
    def first_reflection_ms(self) -> float | None:
        return min((d for d, _ in self.reflections), default=None)

    @property
    def max_extra_s(self) -> float:
        longest = max((d for d, _ in self.reflections), default=0.0) / 1e3
        return longest + self.diffuse_start_ms / 1e3 + 1.2 * self.rt60_s

    def transfer(self, nfft: int, fs: float, seed: int) -> ComplexArray:
        """Complex transfer function (relative to the direct sound) on the
        rFFT grid of an ``nfft``-point transform."""
        freqs = np.fft.rfftfreq(nfft, 1.0 / fs)
        h = np.ones(len(freqs), dtype=np.complex128)
        for delay_ms, gain_db in self.reflections:
            h += 10.0 ** (gain_db / 20.0) * np.exp(-2j * math.pi * freqs * delay_ms / 1e3)
        if self.rt60_s > 0.0:
            rng = np.random.default_rng(seed)
            n_tail = int(1.2 * self.rt60_s * fs)
            t = np.arange(n_tail) / fs
            tail = rng.standard_normal(n_tail) * np.exp(-6.9078 * t / self.rt60_s)
            tail *= math.sqrt(10.0 ** (self.diffuse_db / 10.0) / float(np.sum(tail**2)))
            padded = np.zeros(nfft)
            start = int(self.diffuse_start_ms / 1e3 * fs)
            padded[start : start + n_tail] = tail[: nfft - start]
            h += np.fft.rfft(padded)
        return h


ANECHOIC = RoomModel()
