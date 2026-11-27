# AcoustiScore, David García (DavertBlaze), Medellín, Colombia, 2024
"""Pre-measurement validation: clipping, headroom, noise floor and SNR."""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from ..dsp import a_weighting_db
from ..session import Session
from ..datatypes import FloatArray, Recording


@dataclass(frozen=True)
class ValidationLimits:
    """Thresholds for the pre-measurement checks (engineering defaults, not
    standards: tune them to your own interface and room)."""

    clip_level: float = 0.999
    peak_warn_dbfs: float = -3.0
    peak_low_dbfs: float = -50.0
    snr_warn_db: float = 30.0
    snr_fail_db: float = 15.0
    noise_warn_dba: float = 45.0
    max_latency_s: float = 0.25


@dataclass(frozen=True)
class CheckResult:
    name: str
    status: str  # "pass" | "warn" | "fail"
    value: float | None
    message: str


def noise_levels(noise: FloatArray, fs: int, spl_offset_db: float | None) -> dict[str, float]:
    """Broadband and A-weighted noise level (dBFS RMS, optionally dB SPL)."""
    x = noise - float(np.mean(noise))
    rms = float(np.sqrt(np.mean(x**2)))
    spec = np.fft.rfft(x)
    f = np.fft.rfftfreq(len(x), 1.0 / fs)
    weighted = spec * 10.0 ** (a_weighting_db(f) / 20.0)
    # Parseval for a one-sided spectrum (DC and Nyquist counted once).
    power = (
        np.abs(weighted[0]) ** 2
        + 2.0 * np.sum(np.abs(weighted[1:-1]) ** 2)
        + np.abs(weighted[-1]) ** 2
    ) / len(x) ** 2
    rms_a = float(np.sqrt(power))
    out = {"dbfs": 20 * math.log10(max(rms, 1e-12)), "dbfs_a": 20 * math.log10(max(rms_a, 1e-12))}
    if spl_offset_db is not None:
        out["db_spl"] = out["dbfs"] + spl_offset_db
        out["dba"] = out["dbfs_a"] + spl_offset_db
    return out


def check_clipping(rec: Recording, limits: ValidationLimits) -> CheckResult:
    n = int(np.sum(np.abs(rec.mic) >= limits.clip_level))
    if n:
        return CheckResult("clipping", "fail", float(n), f"{n} clipped samples: lower the level.")
    return CheckResult("clipping", "pass", 0.0, "No clipped samples.")


def check_headroom(rec: Recording, limits: ValidationLimits) -> CheckResult:
    peak = float(np.max(np.abs(rec.mic)))
    db = 20 * math.log10(max(peak, 1e-12))
    if db > limits.peak_warn_dbfs:
        return CheckResult("headroom", "warn", db, f"Peak {db:.1f} dBFS is close to clipping.")
    if db < limits.peak_low_dbfs:
        return CheckResult("headroom", "warn", db, f"Peak {db:.1f} dBFS is very low: raise gain.")
    return CheckResult("headroom", "pass", db, f"Peak {db:.1f} dBFS.")


def estimate_snr_db(rec: Recording, noise: FloatArray | None = None) -> float:
    """Broadband SNR: RMS during the sweep vs RMS of idle noise. When no idle
    recording exists, the pre-sweep silence of the recording itself is used."""
    spec = rec.spec
    start = spec.n_pre + int(0.05 * rec.fs)
    sig = rec.mic[start : spec.n_pre + spec.n_sweep]
    if noise is None:
        noise = rec.mic[: max(int(0.8 * spec.n_pre), 256)]
    s = float(np.sqrt(np.mean((sig - np.mean(sig)) ** 2)))
    n = float(np.sqrt(np.mean((noise - np.mean(noise)) ** 2)))
    return 20 * math.log10(max(s, 1e-12) / max(n, 1e-12))


def check_snr(rec: Recording, noise: FloatArray | None, limits: ValidationLimits) -> CheckResult:
    snr = estimate_snr_db(rec, noise)
    if snr < limits.snr_fail_db:
        return CheckResult("snr", "fail", snr, f"SNR {snr:.1f} dB is too low: raise level.")
    if snr < limits.snr_warn_db:
        return CheckResult("snr", "warn", snr, f"SNR {snr:.1f} dB is marginal for distortion.")
    return CheckResult("snr", "pass", snr, f"SNR {snr:.1f} dB.")


def check_loopback(rec: Recording, limits: ValidationLimits) -> CheckResult:
    if rec.loopback is None:
        return CheckResult(
            "loopback", "warn", None, "No loopback channel: absolute delay/phase unavailable."
        )
    peak = float(np.max(np.abs(rec.loopback)))
    if peak < 1e-3:
        return CheckResult("loopback", "fail", peak, "Loopback channel is silent.")
    return CheckResult("loopback", "pass", peak, "Loopback present.")


def validate_session(
    session: Session,
    limits: ValidationLimits | None = None,
    spl_offset_db: float | None = None,
) -> list[CheckResult]:
    """Run all checks; one entry per check per recording plus noise floor."""
    lim = limits or ValidationLimits()
    results: list[CheckResult] = []
    if session.noise is not None:
        nl = noise_levels(session.noise, session.spec.fs, spl_offset_db)
        value = nl.get("dba", nl["dbfs_a"])
        unit = "dB(A) SPL" if "dba" in nl else "dBFS(A)"
        status = "pass"
        msg = f"Idle noise floor {value:.1f} {unit}."
        if "dba" in nl and nl["dba"] > lim.noise_warn_dba:
            status, msg = "warn", msg + " Quiet the room for better low-level data."
        results.append(CheckResult("noise_floor", status, value, msg))
    else:
        results.append(CheckResult("noise_floor", "warn", None, "No idle noise recording."))
    for rec in session.recordings:
        tag = "near-field" if rec.nearfield else f"{rec.angle_deg:g} deg"
        for check in (
            check_clipping(rec, lim),
            check_headroom(rec, lim),
            check_snr(rec, session.noise, lim),
            check_loopback(rec, lim),
        ):
            results.append(
                CheckResult(
                    f"{check.name} [{tag}, {rec.level_dbfs:g} dBFS]",
                    check.status,
                    check.value,
                    check.message,
                )
            )
    return results


def worst_status(results: list[CheckResult]) -> str:
    order = {"pass": 0, "warn": 1, "fail": 2}
    return max((r.status for r in results), key=lambda s: order[s], default="pass")
