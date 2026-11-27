# AcoustiScore, David García (DavertBlaze), Medellín, Colombia, 2024
"""Virtual measurement microphone with a known (non-flat) response."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from ..dsp import log_grid
from ..datatypes import ComplexArray, FloatArray
from .speaker import Section, sections_to_sos
from ..dsp import sos_response


@dataclass(frozen=True)
class MicModel:
    """``spl_offset_db`` is the SPL (dB re 20 uPa, RMS) that corresponds to a
    recorded digital RMS of 1.0, i.e. ``SPL = 20*log10(rms) + spl_offset_db``."""

    name: str = "sim-mic"
    sections: tuple[Section, ...] = (
        Section("highpass", 12.0, 0.7071),
        Section("peak", 9000.0, 1.2, 2.0),
        Section("peak", 16500.0, 2.0, -2.0),
    )
    spl_offset_db: float = 122.0
    self_noise_db_spl: float = 22.0
    serial: str = "SIM-0001"

    def response(self, freqs: FloatArray, fs_sim: float) -> ComplexArray:
        return sos_response(sections_to_sos(self.sections, fs_sim), freqs, fs_sim)

    def calibration_text(self, cal_error_db: float = 0.0, fs_sim: float = 192_000.0) -> str:
        """Calibration file contents (``freq  dB``), UMIK-style header.

        ``cal_error_db`` adds a smooth error (a tilt) to emulate an imperfect
        calibration file."""
        freqs = np.concatenate([[10.0], log_grid(20.0, 20_000.0, 12)])
        db = 20.0 * np.log10(np.abs(self.response(freqs, fs_sim)))
        db = db + cal_error_db * np.log2(freqs / 1000.0) / 5.0
        lines = [f'"Sens Factor =0.000dB, AGain =0dB, SERIAL: {self.serial}"']
        lines += [f"{f:.3f}\t{d:.3f}" for f, d in zip(freqs, db, strict=True)]
        return "\n".join(lines) + "\n"
