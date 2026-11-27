# AcoustiScore, David García (DavertBlaze), Medellín, Colombia, 2024
"""Full analysis pipeline: session -> :class:`AnalysisResult`."""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

from ..capture.validate import CheckResult, estimate_snr_db, noise_levels, validate_session
from ..config import AnalysisConfig
from ..datatypes import FloatArray, ImpulseResponse, Recording, SweepSpec
from ..dsp import log_grid, smooth_db
from ..session import Session
from .calibration import MicCalibration, parse_calibration
from .csd import CSDResult, compute_csd
from .directivity import DirectivityResult, analyze_directivity
from .distortion import DistortionResult, estimate_noise_psd, harmonic_distortion
from .impedance import ThieleSmallEstimate
from .impulse import deconvolve
from .phase import PhaseResult, analyze_phase
from .spectrum import gated_response, long_window_response
from .splice import SpliceResult, splice_nearfield
from .windowing import GateResult, extract_segment, make_gate


@dataclass
class MeasurementQuality:
    snr_db: float
    ir_snr_db: float
    noise_floor_dba: float | None
    noise_floor_is_spl: bool
    clipped: bool
    cal_applied: bool
    loopback_used: bool
    spl_calibrated: bool
    f_min_hz: float
    gate_ms: float
    gate_method: str
    distance_m: float | None
    nearfield_used: bool
    n_levels: int
    n_angles: int
    repeatability_db: float | None = None
    checks: list[CheckResult] = field(default_factory=list)


@dataclass
class AnalysisResult:
    session_name: str
    spec: SweepSpec
    config: AnalysisConfig
    gate: GateResult
    freqs: FloatArray  # log grid
    level_offset_db: float  # gain dB -> displayed level (SPL if calibrated)
    spl_calibrated: bool
    primary_level_dbfs: float
    fr_freqs: FloatArray  # dense grid (raw gated response)
    fr_db_raw: FloatArray
    l1: FloatArray
    l3: FloatArray
    l6: FloatArray
    l12: FloatArray
    l_long3: FloatArray
    splice6: SpliceResult | None
    splice3: SpliceResult | None
    phase: PhaseResult
    distortion: list[DistortionResult]
    csd: CSDResult
    ir_t_ms: FloatArray
    ir_raw: FloatArray
    ir_windowed: FloatArray
    directivity: DirectivityResult | None
    quality: MeasurementQuality
    impedance: ThieleSmallEstimate | None = None
    notes: list[str] = field(default_factory=list)

    @property
    def scoring_l6(self) -> FloatArray:
        return self.splice6.level_db if self.splice6 is not None else self.l6

    @property
    def scoring_l3(self) -> FloatArray:
        return self.splice3.level_db if self.splice3 is not None else self.l3


def _pick_primary(recs: list[Recording], wanted: float | None) -> Recording:
    if wanted is not None:
        return min(recs, key=lambda r: abs(r.level_dbfs - wanted))
    return recs[len(recs) // 2]


def analyze_session(
    session: Session,
    config: AnalysisConfig | None = None,
    cal: MicCalibration | None = None,
) -> AnalysisResult:
    """Run every analysis stage on ``session``."""
    cfg = config or AnalysisConfig()
    notes: list[str] = []
    if cal is None and session.mic_cal_text:
        cal = parse_calibration(session.mic_cal_text, "session")
    if cal is None:
        notes.append("No microphone calibration: magnitude errors of the mic are NOT corrected.")
    spl_offset = cfg.spl_offset_db
    if spl_offset is None:
        spl_offset = session.meta.get("mic_spl_offset_db")
    if spl_offset is None:
        notes.append("No SPL calibration offset: levels are relative (dB re digital full scale).")

    far = session.far_field(0.0)
    if not far:
        raise ValueError("session has no on-axis (0 deg) far-field recording")
    primary_rec = _pick_primary(far, cfg.primary_level_dbfs)
    irs: dict[int, ImpulseResponse] = {id(r): deconvolve(r) for r in far}
    ir = irs[id(primary_rec)]
    gate = make_gate(ir, cfg.gate)
    grid = log_grid(cfg.grid_f_lo, cfg.grid_f_hi, cfg.grid_ppo)

    offset = 20.0 * math.log10(primary_rec.spec.amplitude / math.sqrt(2.0)) + float(
        spl_offset or 0.0
    )
    fr = gated_response(ir, gate, cal, cfg.nfft)
    l6 = smooth_db(fr.freqs, fr.h, cfg.smoothing_score, grid) + offset
    l12 = smooth_db(fr.freqs, fr.h, cfg.smoothing_resonance, grid) + offset
    l3 = smooth_db(fr.freqs, fr.h, cfg.smoothing_coarse, grid) + offset
    l1 = smooth_db(fr.freqs, fr.h, cfg.smoothing_baseline, grid) + offset
    fr_long = long_window_response(ir, cfg.long_window_ms, cal, cfg.nfft)
    l_long3 = smooth_db(fr_long.freqs, fr_long.h, cfg.smoothing_coarse, grid) + offset

    # Near-field splice (optional).
    splice6 = splice3 = None
    nf_recs = session.near_field()
    if nf_recs:
        nf_ir = deconvolve(nf_recs[len(nf_recs) // 2])
        nf_fr = long_window_response(nf_ir, cfg.nearfield_window_ms, cal, cfg.nfft)
        nf_off = 20.0 * math.log10(nf_recs[len(nf_recs) // 2].spec.amplitude / math.sqrt(2.0))
        nf_off += float(spl_offset or 0.0)
        near6 = smooth_db(nf_fr.freqs, nf_fr.h, cfg.smoothing_score, grid) + nf_off
        near3 = smooth_db(nf_fr.freqs, nf_fr.h, cfg.smoothing_coarse, grid) + nf_off
        splice6 = splice_nearfield(grid, l6, near6, gate.f_min_hz)
        splice3 = splice_nearfield(grid, l3, near3, gate.f_min_hz)
    else:
        notes.append(
            f"No near-field measurement: bass below {gate.f_min_hz:.0f} Hz comes from the "
            "room-affected long-window response (low confidence)."
        )

    seg = extract_segment(ir.data, ir.direct_index, gate.n_pre, gate.window)
    band = (max(gate.f_min_hz, cfg.phase_band_hz[0]), cfg.phase_band_hz[1])
    phase = analyze_phase(seg, ir.fs, gate.n_pre, grid, band)

    raw_len = gate.n_pre + gate.n_post
    seg_raw = extract_segment(ir.data, ir.direct_index, gate.n_pre, np.ones(raw_len))
    csd = compute_csd(seg_raw, ir.fs, gate.n_pre, grid, cfg.csd_slices, cfg.smoothing_score)

    noise_psd = estimate_noise_psd(session.noise, session.spec.fs) if session.noise is not None else None
    dist = [
        harmonic_distortion(
            irs[id(r)], gate, grid, cal, noise_psd, cfg.harmonic_orders,
            cfg.smoothing_score, spl_offset, cfg.nfft,
        )
        for r in far
    ]

    # Directivity from the other horizontal angles at the primary level.
    direc: DirectivityResult | None = None
    angles = session.angles
    if len(angles) >= 3 and 0.0 in angles:
        rows, used = [], []
        for a in angles:
            recs = session.far_field(a)
            if not recs:
                continue
            rec_a = _pick_primary(recs, primary_rec.level_dbfs)
            ir_a = irs[id(primary_rec)] if a == 0.0 else deconvolve(rec_a)
            fr_a = gated_response(ir_a, gate, cal, cfg.nfft)
            rows.append(smooth_db(fr_a.freqs, fr_a.h, cfg.smoothing_score, grid) + offset)
            used.append(a)
        direc = analyze_directivity(grid, used, np.vstack(rows), (max(gate.f_min_hz, 500.0), 10_000.0))

    noise_dba: float | None = None
    if session.noise is not None:
        nl = noise_levels(session.noise, session.spec.fs, spl_offset)
        noise_dba = nl.get("dba", nl["dbfs_a"])
    checks = validate_session(session, spl_offset_db=spl_offset)
    prop = ir.propagation_s
    quality = MeasurementQuality(
        snr_db=estimate_snr_db(primary_rec, session.noise),
        ir_snr_db=float(ir.meta["ir_snr_db"]),
        noise_floor_dba=noise_dba,
        noise_floor_is_spl=spl_offset is not None,
        clipped=any(c.status == "fail" and c.name.startswith("clipping") for c in checks),
        cal_applied=cal is not None,
        loopback_used=ir.loopback_latency_s is not None,
        spl_calibrated=spl_offset is not None,
        f_min_hz=gate.f_min_hz,
        gate_ms=gate.t_gate_s * 1e3,
        gate_method=gate.method,
        distance_m=None if math.isnan(prop) else prop * 343.2,
        nearfield_used=splice6 is not None,
        n_levels=len(far),
        n_angles=len(angles),
        checks=checks,
    )
    t_ms = (np.arange(len(seg)) - gate.n_pre) / ir.fs * 1e3
    return AnalysisResult(
        session_name=session.name,
        spec=session.spec,
        config=cfg,
        gate=gate,
        freqs=grid,
        level_offset_db=offset,
        spl_calibrated=spl_offset is not None,
        primary_level_dbfs=primary_rec.level_dbfs,
        fr_freqs=fr.freqs,
        fr_db_raw=fr.mag_db + offset,
        l1=l1,
        l3=l3,
        l6=l6,
        l12=l12,
        l_long3=l_long3,
        splice6=splice6,
        splice3=splice3,
        phase=phase,
        distortion=dist,
        csd=csd,
        ir_t_ms=t_ms,
        ir_raw=extract_segment(ir.data, ir.direct_index, gate.n_pre, np.ones(len(seg))),
        ir_windowed=seg,
        directivity=direc,
        quality=quality,
        notes=notes,
    )
