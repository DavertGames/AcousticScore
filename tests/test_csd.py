# AcoustiScore, David García (DavertBlaze), Medellín, Colombia, 2024
"""CSD / excess-ringing on synthetic impulse responses."""

import numpy as np
from scipy import signal as sps

from acoustiscore.analysis.csd import compute_csd
from acoustiscore.dsp import biquad_sos, log_grid

FS = 48_000


def _segment(resonance_db: float) -> tuple[np.ndarray, int]:
    """IR of a smooth low-pass, optionally cascaded with a narrow (Q=10) peak at 1 kHz."""
    sections = [sps.butter(2, 8000, fs=FS, output="sos")]
    if resonance_db:
        sections.append(biquad_sos("peak", 1000.0, 10.0, resonance_db, FS))
    sos = np.vstack(sections)
    n_pre, n_post = 24, 480  # 0.5 ms pre, 10 ms span
    x = np.zeros(n_post)
    x[0] = 1.0
    seg = np.zeros(n_pre + n_post)
    seg[n_pre:] = sps.sosfilt(sos, x)
    return seg, n_pre


def test_ringing_resonance_shows_excess_decay_shortfall():
    grid = log_grid(200, 10_000, 24)
    seg, n_pre = _segment(12.0)
    res = compute_csd(seg, FS, n_pre, grid)
    i1k = int(np.argmin(np.abs(grid - 1000)))
    i4k = int(np.argmin(np.abs(grid - 4000)))
    assert res.excess_db[i1k] - res.excess_db[i4k] > 3.0


def test_clean_response_has_no_excess():
    grid = log_grid(200, 10_000, 24)
    seg, n_pre = _segment(0.0)
    res = compute_csd(seg, FS, n_pre, grid)
    assert np.max(np.abs(res.excess_db - np.median(res.excess_db))) < 2.5


def test_csd_shapes_and_normalisation():
    grid = log_grid(200, 10_000, 24)
    seg, n_pre = _segment(12.0)
    res = compute_csd(seg, FS, n_pre, grid, n_slices=10)
    assert res.level_db.shape == (10, len(grid))
    assert np.allclose(res.level_db[0], 0.0)
    assert res.times_s[0] == 0.0 and np.all(np.diff(res.times_s) > 0)
