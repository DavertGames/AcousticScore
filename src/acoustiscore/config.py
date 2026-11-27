# AcoustiScore, David García (DavertBlaze), Medellín, Colombia, 2024
"""Configuration: analysis parameters (dataclass) and scoring weights (YAML)."""

from __future__ import annotations

from dataclasses import dataclass, field
from importlib import resources
from pathlib import Path
from typing import Any

import yaml


@dataclass(frozen=True)
class GateConfig:
    """Time-gating parameters (see ``analysis/windowing.py`` and docs/methodology.md)."""

    mode: str = "auto"  # "auto" (detect reflection) | "fixed"
    fixed_ms: float = 5.0
    min_ms: float = 1.5
    max_ms: float = 25.0
    pre_ms: float = 0.5
    taper_fraction: float = 0.3
    reflection_threshold_db: float = -20.0
    reflection_guard_ms: float = 0.2
    min_gap_ms: float = 1.0
    fmin_factor: float = 1.0


@dataclass
class AnalysisConfig:
    """Parameters of the analysis stage. Defaults are explained in
    ``docs/design_decisions.md``."""

    gate: GateConfig = field(default_factory=GateConfig)
    grid_f_lo: float = 20.0
    grid_f_hi: float = 20_000.0
    grid_ppo: int = 48  # log-grid points per octave
    smoothing_score: float = 6.0  # 1/6 octave: scoring
    smoothing_resonance: float = 12.0  # 1/12 octave: resonance detection
    smoothing_coarse: float = 3.0  # 1/3 octave: bass/treble extension
    smoothing_baseline: float = 1.0  # 1 octave: baseline for resonance prominence
    long_window_ms: float = 300.0  # fallback in-room response for bass
    nearfield_window_ms: float = 120.0  # long: near-field is ~25 dB above reflections
    csd_slices: int = 12
    harmonic_orders: tuple[int, ...] = (2, 3, 4, 5)
    phase_band_hz: tuple[float, float] = (200.0, 10_000.0)
    primary_level_dbfs: float | None = None  # default: middle level
    spl_offset_db: float | None = None  # SPL of digital RMS 1.0 (calibrator)
    nfft: int = 1 << 17


def default_scoring_path() -> Path:
    return Path(str(resources.files("acoustiscore.scoring").joinpath("default_weights.yaml")))


def load_scoring_config(path: str | Path | None = None) -> dict[str, Any]:
    """Load and validate the scoring YAML (defaults if ``path`` is None)."""
    p = Path(path) if path else default_scoring_path()
    cfg = yaml.safe_load(p.read_text(encoding="utf-8"))
    validate_scoring_config(cfg)
    return cfg  # type: ignore[no-any-return]


def validate_scoring_config(cfg: dict[str, Any]) -> None:
    """Fail loudly on malformed configs; every category must declare the
    provenance of its thresholds (sourced | derived | placeholder)."""
    for key in ("weights", "categories"):
        if key not in cfg:
            raise ValueError(f"scoring config is missing '{key}'")
    for name, w in cfg["weights"].items():
        if w < 0:
            raise ValueError(f"weight for '{name}' must be >= 0")
        cat = cfg["categories"].get(name)
        if cat is None:
            raise ValueError(f"weight given for unknown category '{name}'")
        prov = cat.get("provenance", {}).get("thresholds")
        if prov not in ("sourced", "derived", "placeholder"):
            raise ValueError(
                f"category '{name}' needs provenance.thresholds in sourced|derived|placeholder"
            )
    if sum(cfg["weights"].values()) <= 0:
        raise ValueError("at least one weight must be positive")
