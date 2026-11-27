# AcoustiScore, David García (DavertBlaze), Medellín, Colombia, 2024
"""Electrical impedance and Thiele-Small estimates (optional measurement).

SAFETY: never connect an amplifier output to a sound card. Use a resistive
divider sized so the input never exceeds the interface's maximum level, and
a shunt resistor rated for the power it will dissipate. :func:`divider_design`
prints the numbers; it does not make the setup safe for you.

Wiring (voltage method)::

    interface out -> amplifier -> shunt Rs -> speaker -> amplifier return
    input A: voltage across speaker (through the divider)
    input B: voltage across Rs      (through the divider)

    Z(f) = Rs * H_A(f) / H_B(f)
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from ..datatypes import ComplexArray, FloatArray


@dataclass
class ThieleSmallEstimate:
    fs_hz: float
    re_ohm: float
    qms: float
    qes: float
    qts: float
    le_mh: float
    z_max_ohm: float


def impedance_from_transfers(
    h_speaker: ComplexArray, h_shunt: ComplexArray, r_shunt_ohm: float
) -> ComplexArray:
    """Complex impedance from the two deconvolved voltage transfer functions."""
    return r_shunt_ohm * h_speaker / np.where(np.abs(h_shunt) < 1e-12, 1e-12, h_shunt)


def driver_impedance(
    freqs: FloatArray, re: float, le_h: float, fs_hz: float, qms: float, qes: float
) -> ComplexArray:
    """Ground-truth model: ``Re + jwLe`` in series with the parallel-RLC
    motional branch (used by the tests and the simulator)."""
    w = 2.0 * math.pi * np.asarray(freqs, dtype=np.float64)
    r_es = re * qms / qes  # motional resistance at resonance
    x = freqs / fs_hz
    z_mot = r_es / (1.0 + 1j * qms * (x - 1.0 / np.maximum(x, 1e-9)))
    return re + 1j * w * le_h + z_mot


def estimate_thiele_small(freqs: FloatArray, z: ComplexArray) -> ThieleSmallEstimate:
    """Fs from the impedance peak; Qms/Qes from the sqrt(r0) method.

    ``Re`` is the minimum |Z| above the resonance (before the inductance
    rise), ``Le`` is taken from the reactance at the highest frequency
    (assumes an ideal inductor: real voice-coil inductance is lossy).
    """
    mag = np.abs(z)
    valid = (freqs >= 10.0) & (freqs <= 20_000.0)
    f, m = freqs[valid], mag[valid]
    first = f < 500.0
    i_pk = int(np.argmax(np.where(first, m, 0.0)))
    fs_hz, z_max = float(f[i_pk]), float(m[i_pk])
    above = (f > 2.0 * fs_hz) & (f < 3000.0)
    re = float(np.min(m[above])) if np.any(above) else float(np.min(m))
    r0 = z_max / re
    z_target = math.sqrt(re * z_max)
    # Half-power-like points: first crossings of sqrt(Re*Zmax) on each side.
    below = np.where(m[:i_pk] < z_target)[0]
    if len(below):
        j = int(below[-1])
        f1 = float(np.interp(z_target, [m[j], m[j + 1]], [f[j], f[j + 1]]))
    else:
        f1 = fs_hz / 1.1
    after = np.where(m[i_pk:] < z_target)[0]
    if len(after):
        j = i_pk + int(after[0])
        f2 = float(np.interp(z_target, [m[j], m[j - 1]], [f[j], f[j - 1]]))
    else:
        f2 = fs_hz * 1.1
    qms = fs_hz * math.sqrt(r0) / max(f2 - f1, 1e-9)
    qes = qms / max(r0 - 1.0, 1e-9)
    qts = qms * qes / (qms + qes)
    k = len(f) - 1
    le = float(np.imag(z[valid][k]) / (2.0 * math.pi * f[k]) * 1e3)
    return ThieleSmallEstimate(fs_hz, re, qms, qes, qts, le, z_max)


def divider_design(
    amp_vrms_max: float, interface_vrms_max: float, speaker_ohm: float, r_shunt_ohm: float = 1.0
) -> dict[str, float]:
    """Numbers for a safe resistive divider and the shunt dissipation.

    Returns the division ratio needed so that ``amp_vrms_max`` maps below
    ``interface_vrms_max`` (with 6 dB margin) and the worst-case shunt power.
    """
    ratio = amp_vrms_max / (interface_vrms_max / 2.0)
    i_max = amp_vrms_max / (speaker_ohm + r_shunt_ohm)
    return {
        "division_ratio": ratio,
        "shunt_power_w": i_max**2 * r_shunt_ohm,
        "speaker_power_w": i_max**2 * speaker_ohm,
    }
