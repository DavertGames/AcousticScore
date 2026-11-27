# AcoustiScore, David García (DavertBlaze), Medellín, Colombia, 2024
"""Microphone calibration files (``freq  dB  [phase]``, UMIK-style header)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from ..datatypes import ComplexArray, FloatArray


@dataclass(frozen=True)
class MicCalibration:
    """Deviation of the microphone from flat, in dB (positive = the mic reads
    high at that frequency). Correction is the inverse of this curve."""

    freqs: FloatArray
    db: FloatArray
    phase_deg: FloatArray | None = None
    sens_factor_db: float | None = None
    serial: str | None = None
    source: str = ""

    def correction(self, freqs: FloatArray) -> ComplexArray:
        """Complex factor to *multiply* a measured spectrum by."""
        f = np.maximum(np.asarray(freqs, dtype=np.float64), self.freqs[0])
        lf, lx = np.log10(f), np.log10(self.freqs)
        gain_db = np.interp(lf, lx, self.db)
        corr = 10.0 ** (-gain_db / 20.0) + 0j
        if self.phase_deg is not None:
            phase = np.interp(lf, lx, np.unwrap(np.deg2rad(self.phase_deg)))
            corr = corr * np.exp(-1j * phase)
        return corr.astype(np.complex128)


_SENS_RE = re.compile(r"Sens\s*Factor\s*=\s*([-+]?\d+(?:\.\d+)?)\s*dB", re.IGNORECASE)
_SERIAL_RE = re.compile(r"SERIAL\s*:?\s*([\w-]+)", re.IGNORECASE)


def parse_calibration(text: str, source: str = "") -> MicCalibration:
    """Parse UMIK-style (quoted header line) and generic 2/3-column files.

    ``Sens Factor`` is stored for reference but never used implicitly: its
    convention depends on the microphone/interface, so absolute SPL is set
    explicitly with ``spl_offset_db`` (see docs/validation.md).
    """
    sens: float | None = None
    serial: str | None = None
    rows: list[list[float]] = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.startswith('"'):
            m = _SENS_RE.search(line)
            if m:
                sens = float(m.group(1))
            m = _SERIAL_RE.search(line)
            if m:
                serial = m.group(1)
            continue
        if line[0] in "*#;":
            continue
        parts = [p for p in re.split(r"[\s,;]+", line) if p]
        try:
            values = [float(p) for p in parts]
        except ValueError:
            continue  # tolerate stray header text
        if len(values) >= 2:
            rows.append(values[:3])
    if len(rows) < 2:
        raise ValueError("calibration file needs at least two 'freq dB' rows")
    width = min(len(r) for r in rows)
    arr = np.asarray([r[:width] for r in rows], dtype=np.float64)
    arr = arr[np.argsort(arr[:, 0])]
    keep = arr[:, 0] > 0
    arr = arr[keep]
    if np.any(np.diff(arr[:, 0]) <= 0):
        raise ValueError("calibration frequencies must be strictly increasing")
    phase = arr[:, 2] if width >= 3 else None
    return MicCalibration(arr[:, 0], arr[:, 1], phase, sens, serial, source)


def load_calibration(path: str | Path) -> MicCalibration:
    p = Path(path)
    return parse_calibration(p.read_text(encoding="utf-8", errors="replace"), str(p))
