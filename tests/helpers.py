# AcoustiScore, David García (DavertBlaze), Medellín, Colombia, 2024
"""Shared helpers for the test-suite (synthetic data with a known response)."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace

from acoustiscore.capture import SimulationBackend, run_session
from acoustiscore.datatypes import SweepSpec
from acoustiscore.session import Session
from acoustiscore.simulation import Profile, get_profile

# Shorter than the production default to keep the suite fast; every algorithm
# is identical, only the sweep is shorter.
FAST_SPEC = SweepSpec(duration_s=3.0, post_silence_s=0.6)


def make_session(
    profile: Profile | str,
    levels: Sequence[float] = (-30.0, -20.0, -10.0),
    angles: Sequence[float] = (0.0,),
    nearfield: bool = True,
    seed: int = 1,
    spec: SweepSpec = FAST_SPEC,
    loopback: bool = True,
) -> Session:
    prof = get_profile(profile) if isinstance(profile, str) else profile
    return run_session(
        SimulationBackend(prof, seed),
        spec,
        levels,
        angles,
        noise_s=1.5,
        nearfield_level_dbfs=min(levels) if nearfield else None,
        with_loopback=loopback,
        name=f"test_{prof.name}",
        mic_cal_text=prof.mic.calibration_text(),
        meta={"mic_spl_offset_db": prof.mic.spl_offset_db, "simulated": True},
    )


def nonlinear_ideal(a2: float = 0.05, a3: float = 0.10, corner_hz: float = 300.0) -> Profile:
    """Anechoic, flat speaker whose only imperfection is a known polynomial."""
    base = get_profile("ideal")
    spk = replace(base.speaker, nonlin=(a2, a3, 0.0, 0.0), excursion_corner_hz=corner_hz)
    return replace(base, name="ideal_nl", speaker=spk)
