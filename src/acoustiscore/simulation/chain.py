# AcoustiScore, David García (DavertBlaze), Medellín, Colombia, 2024
"""End-to-end simulation of one play/record pass through a virtual setup.

The nonlinear stage runs at 4x the sample rate (FFT-based, brick-wall
interpolation) so that harmonics of high-frequency content do not alias into
the audio band, exactly as in a real (continuous-time) loudspeaker.
"""

from __future__ import annotations

import math
from functools import lru_cache

import numpy as np

from ..dsp import SPEED_OF_SOUND_20C, next_pow2
from ..datatypes import ComplexArray, FloatArray
from .profiles import Profile

OVERSAMPLE = 4
NEARFIELD_DISTANCE_M = 0.05


def _shaped_noise(n: int, fs: float, rng: np.random.Generator, pink: bool) -> FloatArray:
    """Unit-RMS white or pink (1/f power) noise."""
    spec = np.fft.rfft(rng.standard_normal(n))
    if pink:
        f = np.fft.rfftfreq(n, 1.0 / fs)
        spec = spec / np.sqrt(np.maximum(f, 20.0) / 20.0)
    x = np.fft.irfft(spec, n)
    return x / float(np.sqrt(np.mean(x**2)))


@lru_cache(maxsize=6)
def _transfer(
    profile: Profile, n_pad: int, fs: int, angle_deg: float, nearfield: bool, room_seed: int
) -> tuple[ComplexArray, ComplexArray]:
    """Cached ``(G, T)``: pre-filter and the combined post-nonlinearity transfer."""
    n_sim, fs_sim = n_pad * OVERSAMPLE, float(fs * OVERSAMPLE)
    freqs = np.fft.rfftfreq(n_sim, 1.0 / fs_sim)
    spk = profile.speaker
    dist = NEARFIELD_DISTANCE_M if nearfield else spk.distance_m
    sens_db = spk.sensitivity_db + 20.0 * math.log10(spk.distance_m / dist)
    gain = 10.0 ** ((sens_db - profile.mic.spl_offset_db) / 20.0)
    g_pre = spk.pre_filter(freqs)
    total = spk.linear_response(freqs, fs_sim) / g_pre
    total = total * spk.directivity_gain(freqs, angle_deg)
    if not nearfield:
        total = total * profile.room.transfer(n_sim, fs_sim, room_seed)
    delay_s = dist / SPEED_OF_SOUND_20C + profile.interface_latency_ms / 1e3
    total = total * np.exp(-2j * math.pi * freqs * delay_s) * gain
    total = total * profile.mic.response(freqs, fs_sim)
    return g_pre, total


def simulate_capture(
    profile: Profile,
    stimulus: FloatArray,
    fs: int,
    *,
    angle_deg: float = 0.0,
    nearfield: bool = False,
    room_seed: int = 0,
    noise_seed: int = 0,
    with_loopback: bool = True,
    add_noise: bool = True,
) -> tuple[FloatArray, FloatArray | None]:
    """Play ``stimulus`` through the virtual setup; return ``(mic, loopback)``.

    Both signals have the same length as ``stimulus`` and are clipped to
    +/-1 and quantised to 24 bit like a real ADC.
    """
    n_in = len(stimulus)
    spk = profile.speaker
    tail_s = profile.room.max_extra_s + spk.distance_m / SPEED_OF_SOUND_20C
    tail_s += profile.interface_latency_ms / 1e3 + 0.2
    n_pad = next_pow2(n_in + int(tail_s * fs))
    n_sim = n_pad * OVERSAMPLE

    spec_in = np.fft.rfft(stimulus, n_pad)
    spec_up = np.zeros(n_sim // 2 + 1, dtype=np.complex128)
    spec_up[: n_pad // 2 + 1] = spec_in * OVERSAMPLE
    g_pre, total = _transfer(profile, n_pad, fs, float(angle_deg), nearfield, room_seed)

    x = np.fft.irfft(spec_up * g_pre, n_sim)
    y = x.copy()
    for k, a in zip(range(2, 6), spk.nonlin, strict=True):
        if a != 0.0:
            y += a * x**k
    out_spec = np.fft.rfft(y) * total
    out = np.fft.irfft(out_spec[: n_pad // 2 + 1] / OVERSAMPLE, n_pad)[:n_in]

    if add_noise:
        rng = np.random.default_rng(noise_seed)
        offset = profile.mic.spl_offset_db
        out = out + _shaped_noise(n_in, fs, rng, True) * 10.0 ** (
            (profile.ambient_noise_db_spl - offset) / 20.0
        )
        out = out + _shaped_noise(n_in, fs, rng, False) * 10.0 ** (
            (profile.mic.self_noise_db_spl - offset) / 20.0
        )

    loop: FloatArray | None = None
    if with_loopback:
        freqs = np.fft.rfftfreq(n_pad, 1.0 / fs)
        lat = np.exp(-2j * math.pi * freqs * profile.interface_latency_ms / 1e3)
        loop = _adc(np.fft.irfft(spec_in * lat, n_pad)[:n_in])
    return _adc(out), loop


def simulate_noise(profile: Profile, n: int, fs: int, seed: int = 0) -> FloatArray:
    """Idle recording (no stimulus): ambient + microphone self-noise."""
    zero = np.zeros(n)
    mic, _ = simulate_capture(profile, zero, fs, noise_seed=seed, with_loopback=False)
    return mic


def _adc(x: FloatArray) -> FloatArray:
    """Clip to full scale and quantise to 24 bit."""
    return np.round(np.clip(x, -1.0, 1.0) * 2**23) / 2**23
