# AcoustiScore, David García (DavertBlaze), Medellín, Colombia, 2024
"""Aggregation of metrics into category scores and the composite score.

Composite = sum_i w_i * S_i with the weights renormalised over the categories
that could be computed. Sub-metrics inside a category are combined with their
configured weight multiplied by their confidence, so that unreliable
information counts less (rather than being silently trusted). The total comes
with an uncertainty from a Monte Carlo perturbation of the measured response.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field, replace
from typing import Any

import numpy as np

from ..analysis.csd import CSDResult
from ..analysis.directivity import DirectivityResult
from ..analysis.distortion import DistortionResult
from ..analysis.phase import PhaseResult
from ..analysis.pipeline import AnalysisResult
from . import metrics as mt
from .metrics import MetricResult, Peak, ResponseView


@dataclass
class ScoringInputs:
    """Everything the scoring needs; copied and modified by the what-if engine."""

    view: ResponseView
    distortion: list[DistortionResult]
    phase: PhaseResult
    csd: CSDResult
    directivity: DirectivityResult | None
    cal_applied: bool = True
    repeatability_db: float | None = None


@dataclass
class CategoryScore:
    name: str
    label: str
    score: float | None
    weight: float  # configured
    effective_weight: float  # after renormalisation (0 if unavailable)
    confidence: float
    metrics: list[MetricResult]
    available: bool
    reason: str = ""
    provenance: dict[str, str] = field(default_factory=dict)
    references: list[str] = field(default_factory=list)
    note: str = ""


@dataclass
class ScoreCard:
    total: float
    uncertainty: float
    grade: str
    coverage: float
    confidence: float
    categories: dict[str, CategoryScore]
    points_lost: dict[str, float]
    peaks: list[Peak]
    notes: list[str] = field(default_factory=list)


def build_view(a: AnalysisResult) -> ResponseView:
    """Pick the right bass curve/confidence and package the response arrays."""
    ref_band = (300.0, 10_000.0)
    mask = (a.freqs >= ref_band[0]) & (a.freqs <= ref_band[1])
    if a.splice3 is not None:
        bass, conf = a.splice3.level_db, 0.85
    else:
        ref = float(np.mean(a.l3[mask]))
        f6, _ = mt._crossing(a.freqs, a.l3, ref - 6.0, ref_band[0], -1)
        if f6 > a.gate.f_min_hz * 1.05:
            bass, conf = a.l3, 0.9  # extension point lies inside the valid range
        else:
            bass, conf = a.l_long3, 0.4
    return ResponseView(
        freqs=a.freqs, l6=a.scoring_l6, l12=a.l12, l3=a.scoring_l3, l_base=a.l1, bass_l3=bass,
        bass_confidence=conf, f_min_hz=a.gate.f_min_hz,
        lf_from_splice=a.splice6 is not None, fs=a.spec.fs,
    )


def inputs_from_analysis(a: AnalysisResult) -> ScoringInputs:
    return ScoringInputs(
        view=build_view(a), distortion=a.distortion, phase=a.phase, csd=a.csd,
        directivity=a.directivity, cal_applied=a.quality.cal_applied,
        repeatability_db=a.quality.repeatability_db,
    )


def _weighted(parts: list[tuple[float | None, float, float]]) -> tuple[float | None, float]:
    """``parts`` = (score, base_weight, confidence) -> (score, confidence)."""
    use = [(s, w * c, c, w) for s, w, c in parts if s is not None and w * c > 0]
    if not use:
        return None, 0.0
    tw = sum(u[1] for u in use)
    score = sum(u[0] * u[1] for u in use) / tw
    conf = sum(u[2] * u[3] for u in use) / sum(u[3] for u in use)
    return score, conf


def _category(name: str, cfg: dict[str, Any], weight: float, score: float | None, conf: float,
              metrics: list[MetricResult], reason: str = "") -> CategoryScore:
    c = cfg["categories"][name]
    return CategoryScore(
        name=name, label=c["label"], score=score, weight=weight, effective_weight=0.0,
        confidence=conf, metrics=metrics, available=score is not None, reason=reason,
        provenance=dict(c.get("provenance", {})), references=list(c.get("references", [])),
        note=c.get("note", ""),
    )


def score_categories(inp: ScoringInputs, cfg: dict[str, Any]) -> tuple[dict[str, CategoryScore], list[Peak]]:
    cats: dict[str, CategoryScore] = {}
    w = cfg["weights"]
    cc = cfg["categories"]

    m = mt.flatness_metric(inp.view, cc["flatness"])
    cats["flatness"] = _category("flatness", cfg, w.get("flatness", 0.0), m.score, m.confidence, [m])

    ext = mt.extension_metrics(inp.view, cc["extension"])
    s, c = mt.extension_score(ext, cc["extension"])
    cats["extension"] = _category("extension", cfg, w.get("extension", 0.0), s, c, ext)

    dm = mt.distortion_metrics(inp.distortion, cc["distortion"])
    s, c = mt.combine_levels(dm)
    cats["distortion"] = _category("distortion", cfg, w.get("distortion", 0.0), s, c, dm,
                                   "" if s is not None else "No valid distortion band.")

    pm = mt.phase_metrics(inp.phase, inp.view.f_min_hz, cc["phase_gd"])
    ph = cc["phase_gd"]
    s, c = _weighted([(pm[0].score, ph["gd_weight"], pm[0].confidence)]
                     + ([(pm[1].score, ph["phase_weight"], pm[1].confidence)] if len(pm) > 1 else []))
    cats["phase_gd"] = _category("phase_gd", cfg, w.get("phase_gd", 0.0), s, c, pm)

    pk, peaks = mt.peaks_metric(inp.view, cc["resonances"])
    dec = mt.decay_metric(inp.csd, inp.view.f_min_hz, cc["resonances"])
    rc = cc["resonances"]
    s, c = _weighted([(pk.score, rc["peaks_weight"], pk.confidence),
                      (dec.score, rc["decay_weight"], dec.confidence)])
    cats["resonances"] = _category("resonances", cfg, w.get("resonances", 0.0), s, c, [pk, dec])

    if inp.directivity is not None:
        dms = mt.directivity_metrics(inp.directivity, cc["directivity"])
        s, c = _weighted([(m.score, 1.0, m.confidence) for m in dms])
        cats["directivity"] = _category("directivity", cfg, w.get("directivity", 0.0), s, c, dms)
    else:
        cats["directivity"] = _category("directivity", cfg, w.get("directivity", 0.0), None, 0.0, [],
                                        "Needs measurements at >= 3 horizontal angles.")
    return cats, peaks


def _total(cats: dict[str, CategoryScore]) -> tuple[float, float, float]:
    """(total, coverage, confidence); also sets ``effective_weight``."""
    avail = {k: c for k, c in cats.items() if c.available and c.weight > 0}
    all_w = sum(c.weight for c in cats.values())
    tw = sum(c.weight for c in avail.values())
    for c in cats.values():
        c.effective_weight = c.weight / tw if (c.available and c.weight > 0 and tw > 0) else 0.0
    if tw == 0:
        return 0.0, 0.0, 0.0
    total = sum(c.effective_weight * (c.score or 0.0) for c in avail.values())
    conf = sum(c.effective_weight * c.confidence for c in avail.values())
    return total, tw / all_w, conf


def _grade(total: float, cfg: dict[str, Any]) -> str:
    for threshold, label in cfg["grades"]:
        if total >= threshold:
            return str(label)
    return str(cfg["grades"][-1][1])


def monte_carlo_uncertainty(inp: ScoringInputs, cfg: dict[str, Any], sigma_db: float) -> float:
    """Std (points) of the total when the measured response is perturbed by a
    smooth (1/3-octave correlated) Gaussian error of ``sigma_db``."""
    u = cfg.get("uncertainty", {})
    rng = np.random.default_rng(int(u.get("seed", 0)))
    n_draws = int(u.get("n_draws", 64))
    n = len(inp.view.freqs)
    k = max(int(mt._ppo(inp.view.freqs) / 3), 1)
    kernel = np.ones(k) / k
    totals = []
    for _ in range(n_draws):
        delta = np.convolve(rng.standard_normal(n + k), kernel, mode="same")[:n] * math.sqrt(k)
        v = inp.view
        d = delta * sigma_db
        v2 = replace(v, l6=v.l6 + d, l12=v.l12 + d, l3=v.l3 + d, l_base=v.l_base + d,
                     bass_l3=v.bass_l3 + d)
        cats, _ = score_categories(replace(inp, view=v2), cfg)
        totals.append(_total(cats)[0])
    return float(np.std(totals))


def compute_scorecard(inp: ScoringInputs, cfg: dict[str, Any], with_uncertainty: bool = True) -> ScoreCard:
    cats, peaks = score_categories(inp, cfg)
    total, coverage, conf = _total(cats)
    u = cfg.get("uncertainty", {})
    sigma = u.get("fr_sigma_db", 0.5) if inp.cal_applied else u.get("fr_sigma_no_cal_db", 1.5)
    if inp.repeatability_db is not None:
        sigma = max(float(inp.repeatability_db), 0.2)
    unc = monte_carlo_uncertainty(inp, cfg, float(sigma)) if with_uncertainty else 0.0
    lost = {k: c.effective_weight * (100.0 - (c.score or 0.0)) for k, c in cats.items() if c.available}
    notes = []
    if coverage < 1.0:
        missing = [c.label for c in cats.values() if not c.available]
        notes.append(f"Score covers {coverage * 100:.0f}% of the weights; missing: {', '.join(missing)}.")
    return ScoreCard(
        total=round(total, 1), uncertainty=round(unc, 1), grade=_grade(total, cfg),
        coverage=coverage, confidence=conf, categories=cats, points_lost=lost, peaks=peaks, notes=notes,
    )


def score_analysis(a: AnalysisResult, cfg: dict[str, Any], with_uncertainty: bool = True) -> ScoreCard:
    """Convenience: scorecard straight from an analysis result."""
    return compute_scorecard(inputs_from_analysis(a), cfg, with_uncertainty)
