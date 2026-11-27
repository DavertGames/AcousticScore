# AcoustiScore, David García (DavertBlaze), Medellín, Colombia, 2024
"""Sweep generation and inverse filter."""

import math

import numpy as np
from scipy.signal import fftconvolve

from acoustiscore.datatypes import SweepSpec
from acoustiscore.signals import (
    build_stimulus,
    generate_sweep,
    harmonic_delay_s,
    instantaneous_frequency,
    inverse_filter,
)

SPEC = SweepSpec(duration_s=3.0)


def test_sweep_is_synchronized():
    # f_start * L must be an integer (Novak et al.) so harmonics are phase aligned.
    k = SPEC.f_start * SPEC.sweep_rate
    assert abs(k - round(k)) < 1e-9
    assert abs(SPEC.effective_duration_s - SPEC.sweep_rate * SPEC.log_ratio) < 1e-12


def test_sweep_unit_amplitude_and_length():
    x = generate_sweep(SPEC)
    assert len(x) == SPEC.n_sweep
    assert 0.99 < np.max(np.abs(x)) <= 1.0
    assert abs(x[0]) < 1e-6  # faded in


def test_instantaneous_frequency_range():
    _, f = instantaneous_frequency(SPEC)
    assert abs(f[0] - SPEC.f_start) < 1e-9
    assert abs(f[-1] / SPEC.f_end - 1.0) < 1e-3


def test_inverse_filter_gives_flat_unit_impulse():
    x, inv = generate_sweep(SPEC), inverse_filter(SPEC)
    y = fftconvolve(x, inv)
    assert int(np.argmax(np.abs(y))) == len(x) - 1  # zero lag at N-1
    spec = np.abs(np.fft.rfft(y, 1 << 19))
    f = np.fft.rfftfreq(1 << 19, 1 / SPEC.fs)
    band = (f > 50) & (f < 15_000)
    assert np.max(np.abs(20 * np.log10(spec[band]))) < 0.1


def test_harmonic_delay_formula():
    assert harmonic_delay_s(SPEC, 2) == SPEC.sweep_rate * math.log(2)
    assert harmonic_delay_s(SPEC, 1) == 0.0


def test_stimulus_layout():
    s = build_stimulus(SPEC.with_level(-20.0))
    assert len(s) == SPEC.n_total
    assert np.all(s[: SPEC.n_pre] == 0) and np.all(s[SPEC.n_pre + SPEC.n_sweep :] == 0)
    assert abs(np.max(np.abs(s)) - 0.1) < 1e-3
