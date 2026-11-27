# AcoustiScore, David García (DavertBlaze), Medellín, Colombia, 2024
"""What-if engine: re-score after applying EQ (a real computation) or an
assumed physical improvement (a labelled heuristic)."""

from __future__ import annotations

import math
from dataclasses import dataclass, replace
from typing import Any

import numpy as np
from scipy.ndimage import uniform_filter1d

from ..analysis.distortion import DistortionResult
from ..datatypes import FloatArray
from ..dsp import biquad_sos, sos_response
from . import metrics as mt
from .aggregate import ScoringInputs, compute_scorecard


@dataclass(frozen=True)
class EQFilter:
    kind: str  # peak | lowshelf | highshelf
    f0_hz: float
    gain_db: float
    q: float

    def describe(self) -> str:
        names = {"peak": "Peaking", "lowshelf": "Low shelf", "highshelf": "High shelf"}
        return (f"{names.get(self.kind, self.kind)} {self.f0_hz:.0f} Hz, "
                f"{self.gain_db:+.1f} dB, Q {self.q:.1f}")


def eq_gain_db(freqs: FloatArray, filters: list[EQFilter], fs: float) -> FloatArray:
    """Combined magnitude (dB) of the filters on ``freqs`` (RBJ biquads)."""
    total = np.zeros(len(freqs))
    for f in filters:
        sos = biquad_sos(f.kind, f.f0_hz, f.q, f.gain_db, fs)
        total += 20.0 * np.log10(np.abs(sos_response(sos, freqs, fs)))
    return total


def q_from_bandwidth(bw_oct: float) -> float:
    """Peaking-filter Q for a bandwidth in octaves (RBJ definition)."""
    return 1.0 / (2.0 * math.sinh(math.log(2.0) / 2.0 * max(bw_oct, 0.05)))


def _smoothed_gain(g: FloatArray, ppo: float, fraction: float) -> FloatArray:
    """Gain curve seen through a 1/``fraction``-octave moving average (dB)."""
    return uniform_filter1d(g, size=max(int(ppo / fraction), 1), mode="nearest")


def with_eq(inp: ScoringInputs, filters: list[EQFilter]) -> ScoringInputs:
    """Apply EQ to the response arrays. Each curve receives the EQ gain seen
    through its own smoothing width, so prominence over the 1-octave baseline
    changes realistically (a narrow notch must not move its own baseline)."""
    v = inp.view
    g = eq_gain_db(v.freqs, filters, float(v.fs))
    ppo = mt._ppo(v.freqs)
    return replace(inp, view=replace(
        v,
        l6=v.l6 + _smoothed_gain(g, ppo, 6.0),
        l12=v.l12 + _smoothed_gain(g, ppo, 12.0),
        l3=v.l3 + _smoothed_gain(g, ppo, 3.0),
        l_base=v.l_base + _smoothed_gain(g, ppo, 1.0),
        bass_l3=v.bass_l3 + _smoothed_gain(g, ppo, 3.0),
    ))


def with_distortion_reduced(inp: ScoringInputs, reduction_db: float, f_hi_hz: float) -> ScoringInputs:
    """Assume every harmonic below ``f_hi_hz`` is ``reduction_db`` lower."""
    new: list[DistortionResult] = []
    for d in inp.distortion:
        sel = d.freqs <= f_hi_hz
        harm = {n: np.where(sel, h - reduction_db, h) for n, h in d.harmonics_db.items()}
        new.append(replace(d, harmonics_db=harm, thd_db=np.where(sel, d.thd_db - reduction_db, d.thd_db),
                           thdn_db=np.where(sel, d.thdn_db - reduction_db, d.thdn_db)))
    return replace(inp, distortion=new)


def with_phase_scaled(inp: ScoringInputs, factor: float) -> ScoringInputs:
    ph = inp.phase
    return replace(inp, phase=replace(
        ph, excess_gd_s=ph.excess_gd_s * factor, excess_phase_deg=ph.excess_phase_deg * factor,
        rms_excess_phase_deg=ph.rms_excess_phase_deg * factor))


def with_ringing_scaled(inp: ScoringInputs, factor: float) -> ScoringInputs:
    return replace(inp, csd=replace(inp.csd, excess_db=inp.csd.excess_db * factor))


def with_directivity_ideal(inp: ScoringInputs) -> ScoringInputs:
    if inp.directivity is None:
        return inp
    return replace(inp, directivity=replace(inp.directivity, di_residual_db=0.0, irregularity_db=0.0))


def total_score(inp: ScoringInputs, cfg: dict[str, Any]) -> float:
    return compute_scorecard(inp, cfg, with_uncertainty=False).total


def delta_points(base: ScoringInputs, modified: ScoringInputs, cfg: dict[str, Any]) -> float:
    return total_score(modified, cfg) - total_score(base, cfg)


def suggest_flatness_eq(
    inp: ScoringInputs, cfg_flat: dict[str, Any], max_filters: int = 4,
    max_boost_db: float = 3.0, max_cut_db: float = 8.0, threshold_db: float = 1.5,
) -> list[EQFilter]:
    """Greedy parametric-EQ fit to flatten the 1/6-octave response.

    Cuts are applied fully; boosts are capped (deep narrow dips are usually
    cancellations and cannot be filled by EQ)."""
    v = inp.view
    lo = cfg_flat["band_hz"][0] if v.lf_from_splice else max(cfg_flat["band_hz"][0], v.f_min_hz)
    hi = cfg_flat["band_hz"][1]
    mask = (v.freqs >= lo) & (v.freqs <= hi)
    idx = np.where(mask)[0]
    target = float(np.mean(v.l6[mask]))
    ppo = mt._ppo(v.freqs)
    curve = v.l6.copy()
    out: list[EQFilter] = []
    handled = np.zeros(len(v.freqs), dtype=bool)  # regions already treated
    for _ in range(max_filters):
        r = curve - target
        cand = idx[~handled[idx]]
        if len(cand) == 0:
            break
        i = int(cand[np.argmax(np.abs(r[cand]))])
        if abs(r[i]) < threshold_db:
            break
        sign = np.sign(r[i])
        j1 = j2 = i
        while j1 - 1 >= idx[0] and np.sign(r[j1 - 1]) == sign and abs(r[j1 - 1]) >= 0.5 * abs(r[i]):
            j1 -= 1
        while j2 + 1 <= idx[-1] and np.sign(r[j2 + 1]) == sign and abs(r[j2 + 1]) >= 0.5 * abs(r[i]):
            j2 += 1
        bw = max((j2 - j1 + 1) / ppo, 0.2)
        gain = float(np.clip(-r[i], -max_cut_db, max_boost_db))
        flt = EQFilter("peak", float(v.freqs[i]), gain, float(np.clip(q_from_bandwidth(bw), 0.7, 8.0)))
        out.append(flt)
        curve = curve + eq_gain_db(v.freqs, [flt], float(v.fs))
        pad = int(ppo / 6)
        handled[max(j1 - pad, 0) : j2 + pad + 1] = True
    return out


def suggest_bass_shelf(inp: ScoringInputs, cfg: dict[str, Any]) -> EQFilter | None:
    """Low-shelf boost (2-6 dB) that maximises the computed score gain."""
    base = total_score(inp, cfg)
    f3 = next((m.value for m in mt.extension_metrics(inp.view, cfg["categories"]["extension"])
               if m.name == "bass_f3" and m.value), None)
    if f3 is None:
        return None
    best: tuple[float, EQFilter] | None = None
    for gain in (2.0, 3.0, 4.0, 5.0, 6.0):
        flt = EQFilter("lowshelf", float(f3 * 1.3), gain, 0.7)
        d = total_score(with_eq(inp, [flt]), cfg) - base
        if best is None or d > best[0] + 0.05:
            best = (d, flt)
    return best[1] if best and best[0] > 0.1 else None
