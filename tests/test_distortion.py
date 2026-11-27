# AcoustiScore, David García (DavertBlaze), Medellín, Colombia, 2024
"""THD from a log sweep must match the closed form of the Hammerstein simulator."""

import numpy as np
import pytest

from acoustiscore.analysis import analyze_session
from helpers import nonlinear_ideal

FS_SIM = 48_000 * 4


@pytest.mark.parametrize("order", [2, 3])
def test_harmonics_match_analytic(nonlinear_session, order):
    a = analyze_session(nonlinear_session)
    speaker = nonlinear_ideal().speaker
    top = max(a.distortion, key=lambda d: d.level_dbfs)
    errs = []
    for f in (100.0, 200.0, 400.0, 800.0, 1600.0):
        i = int(np.argmin(np.abs(top.freqs - f)))
        measured = top.harmonics_db[order][i]
        expected = 20 * np.log10(
            speaker.expected_harmonic_ratio(float(top.freqs[i]), top.level_dbfs, order, FS_SIM)
        )
        errs.append(measured - expected)
    assert np.max(np.abs(errs)) < 1.5  # dB; starting target, see docs/validation.md


def test_distortion_scales_with_level(nonlinear_session):
    a = analyze_session(nonlinear_session)
    lo, hi = sorted(a.distortion, key=lambda d: d.level_dbfs)
    i = int(np.argmin(np.abs(lo.freqs - 300.0)))
    # H2 is proportional to amplitude: +10 dB drive -> +10 dB; H3 to amplitude^2 -> +20 dB.
    assert abs((hi.harmonics_db[2][i] - lo.harmonics_db[2][i]) - 10.0) < 1.5
    assert abs((hi.harmonics_db[3][i] - lo.harmonics_db[3][i]) - 20.0) < 2.0


def test_linear_speaker_has_negligible_distortion(ideal_analysis):
    top = max(ideal_analysis.distortion, key=lambda d: d.level_dbfs)
    i = int(np.argmin(np.abs(top.freqs - 500.0)))
    assert top.thd_db[i] < -65.0  # method floor for a distortion-free system


def test_harmonics_above_sweep_band_are_invalid(nonlinear_session):
    a = analyze_session(nonlinear_session)
    top = max(a.distortion, key=lambda d: d.level_dbfs)
    i = int(np.argmin(np.abs(top.freqs - 8000.0)))
    assert np.isnan(top.harmonics_db[3][i])  # 3 * 8 kHz > f_end
    assert not np.isnan(top.harmonics_db[2][i])


def test_thdn_is_never_below_thd(nonlinear_session):
    a = analyze_session(nonlinear_session)
    for d in a.distortion:
        ok = ~np.isnan(d.thd_db)
        assert np.all(d.thdn_db[ok] >= d.thd_db[ok] - 1e-9)
