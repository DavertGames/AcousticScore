# AcoustiScore, David García (DavertBlaze), Medellín, Colombia, 2026
"""Real-time spectrum analysis: FFT, fractional-octave bands, ballistics.

Levels are **dBFS with a sine's peak = 0 dB**: the power of every band is the
integral of the (Parseval-normalised) bin powers inside the band edges, plus
3.01 dB. A full-scale sine therefore reads 0 dBFS in any band mode, whatever
its position relative to the FFT bins, and broadband noise reads lower in
narrower bands, as it physically should.

``fine`` is different on purpose: it is the *per-bin amplitude spectrum* sampled
on 1/48-octave points (peak preserving), the usual view for tones and distortion
products, where a bin-centred sine of amplitude A reads 20*log10(A) within the
Hann scalloping loss (up to 1.4 dB).

A band narrower than about four FFT bins (the Hann main lobe) cannot resolve a
tone: it under-reads. :attr:`SpectrumAnalyzer.resolved_from_hz` tells the
interface below which frequency to warn the user (a larger FFT lowers it).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from scipy.signal import get_window

from ..datatypes import FloatArray
from ..dsp import a_weighting_db

MODES = {"fine": 48.0, "1/12": 12.0, "1/6": 6.0, "1/3": 3.0}
FFT_SIZES = (2048, 4096, 8192, 16384, 32768)
AVERAGING = {"fast": 0.125, "slow": 1.0, "inf": None}  # time constants (s)
WEIGHTINGS = ("Z", "A", "C")
SINE_PEAK_OFFSET_DB = 10.0 * math.log10(2.0)  # rms -> peak-referenced level
F_MIN, F_MAX = 20.0, 20_000.0
FLOOR_DB = -140.0


def c_weighting_db(freqs: FloatArray) -> FloatArray:
    """C-weighting (IEC 61672-1 analytic expression), 0 dB at 1 kHz."""
    f2 = np.maximum(np.asarray(freqs, dtype=np.float64), 1e-3) ** 2
    num = 12194.0**2 * f2
    den = (f2 + 20.6**2) * (f2 + 12194.0**2)
    return 20.0 * np.log10(num / den) + 0.0619


def band_centers(mode: str) -> FloatArray:
    """Centres (Hz) of base-2 fractional-octave bands covering 20 Hz-20 kHz."""
    n = MODES[mode]
    half = 2.0 ** (1.0 / (2.0 * n))
    k = np.arange(-int(12 * n), int(6 * n) + 1)
    centres = 1000.0 * 2.0 ** (k / n)
    return centres[(centres >= F_MIN / half) & (centres <= F_MAX * half)]


def band_edges(centres: FloatArray, mode: str) -> tuple[FloatArray, FloatArray]:
    half = 2.0 ** (1.0 / (2.0 * MODES[mode]))
    return centres / half, centres * half


def weighting_curve(name: str, freqs: FloatArray) -> FloatArray:
    if name == "A":
        return a_weighting_db(freqs)
    if name == "C":
        return c_weighting_db(freqs)
    return np.zeros(len(freqs))


@dataclass
class Settings:
    mode: str = "1/3"
    fft_size: int = 8192
    averaging: str = "fast"
    weighting: str = "Z"
    tilt_db_per_oct: float = 0.0
    peak_hold: bool = True
    peak_hold_s: float = 2.0
    peak_decay_db_s: float = 12.0
    spl_offset_db: float | None = None

    def validate(self) -> None:
        if self.mode not in MODES:
            raise ValueError(f"mode must be one of {list(MODES)}")
        if self.fft_size not in FFT_SIZES:
            raise ValueError(f"fft_size must be one of {list(FFT_SIZES)}")
        if self.averaging not in AVERAGING:
            raise ValueError(f"averaging must be one of {list(AVERAGING)}")
        if self.weighting not in WEIGHTINGS:
            raise ValueError(f"weighting must be one of {list(WEIGHTINGS)}")
        if not -12.0 <= self.tilt_db_per_oct <= 12.0:
            raise ValueError("tilt must be within +/-12 dB/octave")


class SpectrumAnalyzer:
    """Turns the most recent ``fft_size`` samples into display frames."""

    def __init__(self, fs: int, settings: Settings | None = None) -> None:
        self.fs = int(fs)
        self.settings = settings or Settings()
        self.settings.validate()
        self._clip_hold = 0.0
        self._rebuild()

    # ------------------------------------------------------------------ setup
    def configure(self, **changes: object) -> bool:
        """Apply settings; returns True when the band axis changed."""
        old_mode, old_fft = self.settings.mode, self.settings.fft_size
        new = Settings(**{**self.settings.__dict__, **changes})
        new.validate()
        self.settings = new
        axis_changed = new.mode != old_mode
        if axis_changed or new.fft_size != old_fft:
            self._rebuild()
        return axis_changed

    def set_sample_rate(self, fs: int) -> None:
        self.fs = int(fs)
        self._rebuild()

    def _rebuild(self) -> None:
        s = self.settings
        n = s.fft_size
        self.window = get_window("hann", n, fftbins=True)
        self.win_power = float(np.sum(self.window**2))
        self.bin_freqs = np.fft.rfftfreq(n, 1.0 / self.fs)
        df = self.bin_freqs[1]
        self.bin_edges = (np.arange(len(self.bin_freqs) + 1) - 0.5) * df
        self.centres = band_centers(s.mode)
        self.lo, self.hi = band_edges(self.centres, s.mode)
        self.avg_power: FloatArray | None = None
        self.avg_count = 0
        self.peaks = np.full(len(self.centres), FLOOR_DB)
        self.hold = np.zeros(len(self.centres))
        self._a_bins = 10.0 ** (a_weighting_db(self.bin_freqs) / 10.0)

    def reset_peaks(self) -> None:
        self.peaks[:] = FLOOR_DB
        self.hold[:] = 0.0

    def reset_average(self) -> None:
        self.avg_power = None
        self.avg_count = 0

    # ---------------------------------------------------------------- compute
    def bin_power(self, samples: FloatArray) -> FloatArray:
        """One-sided power per bin; ``sum`` = mean square of the signal."""
        n = self.settings.fft_size
        x = np.zeros(n)
        take = samples[-n:]
        x[n - len(take):] = take
        spec = np.fft.rfft(x * self.window)
        p = np.abs(spec) ** 2 / (n * self.win_power)
        p[1:-1] *= 2.0
        return p

    @property
    def resolved_from_hz(self) -> float:
        """Lowest frequency where a band is at least four bins wide."""
        n = MODES[self.settings.mode]
        width = 2.0 ** (1.0 / (2.0 * n)) - 2.0 ** (-1.0 / (2.0 * n))
        return 4.0 * float(self.bin_freqs[1]) / width

    def band_levels(self, power: FloatArray) -> FloatArray:
        """Band levels in dBFS (sine peak = 0 dB), before weighting/tilt."""
        if self.settings.mode == "fine":
            return self._fine_levels(power)
        cum = np.concatenate([[0.0], np.cumsum(power)])
        band = np.interp(self.hi, self.bin_edges, cum) - np.interp(self.lo, self.bin_edges, cum)
        return 10.0 * np.log10(np.maximum(band, 1e-30)) + SINE_PEAK_OFFSET_DB

    def _fine_levels(self, power: FloatArray) -> FloatArray:
        """Per-bin amplitude (sine peak = 0 dB), max-hold inside each 1/48-oct point."""
        n = self.settings.fft_size
        coherent = float(np.sum(self.window))
        amp = 2.0 * np.sqrt(np.maximum(power, 0.0) * n * self.win_power / 2.0) / coherent
        db = 20.0 * np.log10(np.maximum(amp, 1e-9))
        out = np.interp(self.centres, self.bin_freqs, db)  # points between bins
        i_lo = np.searchsorted(self.bin_freqs, self.lo, side="left")
        i_hi = np.searchsorted(self.bin_freqs, self.hi, side="right")
        has = i_hi > i_lo
        if np.any(has):
            seg_max = np.array([db[a:b].max() for a, b in zip(i_lo[has], i_hi[has], strict=True)])
            out[has] = np.maximum(out[has], seg_max)
        return out

    def process(self, samples: FloatArray, dt: float) -> dict[str, object]:
        """Analyse the latest samples; ``dt`` is the time since the last call."""
        s = self.settings
        power = self.bin_power(samples)
        tau = AVERAGING[s.averaging]
        if self.avg_power is None:
            self.avg_power, self.avg_count = power.copy(), 1
        elif tau is None:
            self.avg_count += 1
            self.avg_power += (power - self.avg_power) / self.avg_count
        else:
            alpha = 1.0 - math.exp(-max(dt, 1e-3) / tau)
            self.avg_power += alpha * (power - self.avg_power)
        levels = self.band_levels(self.avg_power)
        levels = levels + weighting_curve(s.weighting, self.centres)
        levels = levels + s.tilt_db_per_oct * np.log2(self.centres / 1000.0)
        levels = np.maximum(levels, FLOOR_DB)
        if s.peak_hold:
            rising = levels >= self.peaks
            self.peaks = np.where(rising, levels, self.peaks)
            self.hold = np.where(rising, s.peak_hold_s, self.hold - dt)
            fall = np.where(self.hold <= 0.0, s.peak_decay_db_s * dt, 0.0)
            self.peaks = np.maximum(self.peaks - fall, FLOOR_DB)
        else:
            self.peaks = levels.copy()
        return self._frame(samples, levels, dt)

    def _frame(self, samples: FloatArray, levels: FloatArray, dt: float) -> dict[str, object]:
        s = self.settings
        recent = samples[-max(int(0.1 * self.fs), 256):]
        peak = float(np.max(np.abs(recent))) if len(recent) else 0.0
        rms = float(np.sqrt(np.mean(recent**2))) if len(recent) else 0.0
        self._clip_hold = 2.0 if peak >= 0.999 else max(self._clip_hold - dt, 0.0)
        spl_a = None
        if s.spl_offset_db is not None and self.avg_power is not None:
            p_a = float(np.sum(self.avg_power * self._a_bins))
            spl_a = 10.0 * math.log10(max(p_a, 1e-30)) + s.spl_offset_db
        return {
            "bands": np.round(levels, 1).tolist(),
            "peaks": np.round(self.peaks, 1).tolist(),
            "peak_dbfs": round(20.0 * math.log10(max(peak, 1e-9)), 1),
            "rms_dbfs": round(20.0 * math.log10(max(rms, 1e-9)), 1),
            "clip": self._clip_hold > 0.0,
            "spl_a": None if spl_a is None else round(spl_a, 1),
        }
