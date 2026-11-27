# AcoustiScore, David García (DavertBlaze), Medellín, Colombia, 2024
"""The virtual loudspeaker: determinism, delays and clipping."""

import numpy as np
import pytest

from acoustiscore.analysis.impulse import deconvolve
from acoustiscore.datatypes import Recording
from acoustiscore.signals import build_stimulus
from acoustiscore.simulation import PROFILES, floor_bounce, get_profile, simulate_capture
from acoustiscore.simulation.chain import _adc
from helpers import FAST_SPEC


def test_registry_and_unknown_profile():
    assert {"ideal", "bookshelf", "fullrange", "budget"} <= set(PROFILES)
    with pytest.raises(KeyError):
        get_profile("nope")


def test_floor_bounce_matches_geometry():
    extra_ms, gain_db = floor_bounce(1.0, 1.0, 1.0)
    assert abs(extra_ms - 3.6) < 0.05  # (sqrt(5) - 1) m / 343.2 m/s
    assert -12 < gain_db < -6


def test_simulation_is_deterministic():
    p, stim = get_profile("bookshelf"), build_stimulus(FAST_SPEC)
    a, _ = simulate_capture(p, stim, FAST_SPEC.fs, room_seed=3, noise_seed=5)
    b, _ = simulate_capture(p, stim, FAST_SPEC.fs, room_seed=3, noise_seed=5)
    c, _ = simulate_capture(p, stim, FAST_SPEC.fs, room_seed=3, noise_seed=6)
    assert np.array_equal(a, b)
    assert not np.array_equal(a, c)


def test_delay_and_latency_are_recovered():
    p = get_profile("ideal")
    mic, loop = simulate_capture(p, build_stimulus(FAST_SPEC), FAST_SPEC.fs)
    ir = deconvolve(Recording(mic, FAST_SPEC.fs, FAST_SPEC, loop))
    assert abs(ir.loopback_latency_s - p.interface_latency_ms / 1e3) < 2e-4
    expected = p.speaker.distance_m / 343.2
    assert abs(ir.propagation_s - expected) < 1.5e-4  # about 5 cm


def test_adc_clips_and_quantises():
    out = _adc(np.array([-2.0, 0.0, 0.5, 2.0]))
    assert out[0] == -1.0 and out[-1] == 1.0
    assert abs(out[2] - 0.5) < 2**-23
