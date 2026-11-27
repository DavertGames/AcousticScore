# AcoustiScore, David García (DavertBlaze), Medellín, Colombia, 2024
"""Audio backend protocol and the simulation backend."""

from __future__ import annotations

from typing import Protocol

from ..signals import build_stimulus
from ..simulation import Profile, simulate_capture, simulate_noise
from ..datatypes import FloatArray, Recording, SweepSpec


class AudioBackend(Protocol):
    """Anything that can play the sweep and record the response.

    Hardware and simulation implement the same interface, so every stage
    downstream is identical in both cases.
    """

    name: str

    def play_record(
        self,
        spec: SweepSpec,
        *,
        angle_deg: float = 0.0,
        nearfield: bool = False,
        with_loopback: bool = True,
    ) -> Recording: ...

    def record_idle(self, duration_s: float, fs: int) -> FloatArray: ...


class SimulationBackend:
    """Plays the stimulus through a virtual loudspeaker (no hardware needed)."""

    def __init__(self, profile: Profile, seed: int = 0) -> None:
        self.profile = profile
        self.seed = seed
        self.name = f"simulation:{profile.name}"
        self._counter = 0

    def _next_noise_seed(self) -> int:
        self._counter += 1
        return self.seed * 1000 + self._counter

    def play_record(
        self,
        spec: SweepSpec,
        *,
        angle_deg: float = 0.0,
        nearfield: bool = False,
        with_loopback: bool = True,
    ) -> Recording:
        mic, loop = simulate_capture(
            self.profile,
            build_stimulus(spec),
            spec.fs,
            angle_deg=angle_deg,
            nearfield=nearfield,
            room_seed=self.seed,
            noise_seed=self._next_noise_seed(),
            with_loopback=with_loopback,
        )
        return Recording(mic, spec.fs, spec, loop, angle_deg, nearfield)

    def record_idle(self, duration_s: float, fs: int) -> FloatArray:
        return simulate_noise(self.profile, int(duration_s * fs), fs, self._next_noise_seed())
