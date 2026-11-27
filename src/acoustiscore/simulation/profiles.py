# AcoustiScore, David García (DavertBlaze), Medellín, Colombia, 2024
"""Ready-made virtual loudspeakers (and their rooms) for demos and tests.

The parameters are *plausible* but invented: they exist to exercise the
pipeline with a known truth, they do not model a specific commercial product.
"""

from __future__ import annotations

from dataclasses import dataclass

from .microphone import MicModel
from .room import ANECHOIC, RoomModel, floor_bounce
from .speaker import Section, SpeakerModel

_FLOOR = floor_bounce(1.0, 1.0, 1.0)  # 1 m away, both at 1 m height -> ~3.6 ms

TYPICAL_ROOM = RoomModel(
    reflections=(
        (_FLOOR[0], _FLOOR[1]),
        (5.6, -12.0),  # side wall
        (6.3, -13.0),  # ceiling
        (9.0, -14.0),  # back wall
    ),
    rt60_s=0.45,
    diffuse_db=-24.0,
    diffuse_start_ms=15.0,
)


@dataclass(frozen=True)
class Profile:
    """A virtual measurement setup: speaker + room + mic + environment."""

    name: str
    description: str
    speaker: SpeakerModel
    room: RoomModel
    mic: MicModel
    ambient_noise_db_spl: float = 34.0
    interface_latency_ms: float = 11.3


def _b4(f0: float) -> tuple[Section, Section]:
    """4th-order Butterworth high-pass (ported box, B4 alignment)."""
    return Section("highpass", f0, 0.5412), Section("highpass", f0, 1.3066)


IDEAL = Profile(
    name="ideal",
    description="Flat, distortion-free, minimum-phase speaker in an anechoic room (upper bound).",
    speaker=SpeakerModel(
        name="ideal",
        sections=(Section("highpass", 15.0, 0.7071), Section("lowpass", 40_000.0, 0.7071)),
        nonlin=(0.0, 0.0, 0.0, 0.0),
        beam_db_at_60deg=0.0,  # omnidirectional
    ),
    room=ANECHOIC,
    mic=MicModel(),
    ambient_noise_db_spl=30.0,
)

BOOKSHELF = Profile(
    name="bookshelf",
    description="Good ported 2-way bookshelf: B4 bass roll-off at 52 Hz, small crossover "
    "dip and a mild cabinet resonance.",
    speaker=SpeakerModel(
        name="bookshelf",
        sections=(
            *_b4(52.0),
            Section("peak", 470.0, 4.0, 2.5),  # cabinet panel resonance
            Section("peak", 2300.0, 1.2, -1.8),  # crossover summation dip
            Section("allpass", 2400.0, 0.7),  # driver offset around crossover
            Section("peak", 11500.0, 3.0, 2.0),  # tweeter dome peak
            Section("lowpass", 26_000.0, 0.7071),
        ),
        nonlin=(0.03, 0.08, 0.0, 0.0),
        excursion_corner_hz=250.0,
        beam_db_at_60deg=6.0,
        beam_freq_hz=6000.0,
        lobe_freq_hz=2400.0,
        lobe_depth_db=2.0,
    ),
    room=TYPICAL_ROOM,
    mic=MicModel(),
)

FULLRANGE = Profile(
    name="fullrange",
    description="Small full-range driver in a sealed box: limited bass, cone break-up peaks "
    "and moderate distortion.",
    speaker=SpeakerModel(
        name="fullrange",
        sections=(
            Section("highpass", 95.0, 0.85),
            Section("peak", 900.0, 1.5, 2.5),
            Section("peak", 4800.0, 2.5, 6.0),  # cone break-up
            Section("peak", 8600.0, 3.5, 5.0),
            Section("peak", 13_500.0, 2.0, -5.0),
            Section("lowpass", 15_500.0, 0.7071),
        ),
        nonlin=(0.05, 0.10, 0.0, 0.0),
        excursion_corner_hz=350.0,
        beam_db_at_60deg=9.0,
        beam_freq_hz=5000.0,
    ),
    room=TYPICAL_ROOM,
    mic=MicModel(),
)

BUDGET = Profile(
    name="budget",
    description="Poor budget speaker: weak bass, several cabinet/driver resonances, "
    "misaligned crossover and high distortion.",
    speaker=SpeakerModel(
        name="budget",
        sections=(
            Section("highpass", 110.0, 0.95),
            Section("peak", 380.0, 1.5, 5.0),
            Section("peak", 1100.0, 2.0, 4.5),
            Section("peak", 3200.0, 1.3, -7.0),  # crossover hole
            Section("allpass", 3000.0, 1.6),
            Section("allpass", 3000.0, 1.6),
            Section("peak", 6500.0, 2.0, 6.0),
            Section("peak", 9500.0, 3.0, -4.0),
            Section("lowpass", 12_000.0, 0.7071),
        ),
        nonlin=(0.12, 0.25, 0.0, 0.0),
        excursion_corner_hz=450.0,
        beam_db_at_60deg=8.0,
        beam_freq_hz=4000.0,
        lobe_freq_hz=3000.0,
        lobe_depth_db=6.0,
    ),
    room=TYPICAL_ROOM,
    mic=MicModel(),
    ambient_noise_db_spl=38.0,
)

PROFILES: dict[str, Profile] = {p.name: p for p in (IDEAL, BOOKSHELF, FULLRANGE, BUDGET)}


def get_profile(name: str) -> Profile:
    try:
        return PROFILES[name]
    except KeyError:
        raise KeyError(f"unknown profile {name!r}; available: {', '.join(PROFILES)}") from None
