# AcoustiScore, David García (DavertBlaze), Medellín, Colombia, 2024
"""Impedance / Thiele-Small, directivity and validation helpers."""

import numpy as np
import pytest

from acoustiscore.analysis import analyze_session
from acoustiscore.analysis.impedance import (
    divider_design,
    driver_impedance,
    estimate_thiele_small,
    impedance_from_transfers,
)
from acoustiscore.validation import loopback_distortion_floor, repeatability
from helpers import make_session


@pytest.mark.parametrize("fs,qms,qes", [(55.0, 4.5, 0.55), (38.0, 3.0, 0.4), (120.0, 2.0, 0.8)])
def test_thiele_small_recovery(fs, qms, qes):
    f = np.linspace(5, 20_000, 200_000)
    z = driver_impedance(f, 6.0, 0.0004, fs, qms, qes)
    est = estimate_thiele_small(f, z)
    assert est.fs_hz == pytest.approx(fs, rel=0.02)
    assert est.re_ohm == pytest.approx(6.0, rel=0.03)
    assert est.qms == pytest.approx(qms, rel=0.05)
    assert est.qts == pytest.approx(qms * qes / (qms + qes), rel=0.12)
    assert est.le_mh == pytest.approx(0.4, rel=0.05)


def test_impedance_from_transfers_and_divider():
    z = impedance_from_transfers(np.array([2.0 + 0j]), np.array([0.5 + 0j]), 1.0)
    assert abs(z[0] - 4.0) < 1e-12
    d = divider_design(amp_vrms_max=20.0, interface_vrms_max=2.0, speaker_ohm=4.0, r_shunt_ohm=1.0)
    assert d["division_ratio"] == pytest.approx(20.0)
    assert d["shunt_power_w"] == pytest.approx(16.0)  # (20 V / 5 ohm)^2 * 1 ohm


def test_directivity_distinguishes_omni_from_beaming():
    ideal = analyze_session(make_session("ideal", levels=(-20.0,), angles=(0.0, 30.0, 60.0), nearfield=False))
    book = analyze_session(
        make_session("bookshelf", levels=(-20.0,), angles=(0.0, 30.0, 60.0), nearfield=False)
    )
    assert np.allclose(ideal.directivity.relative_db[0], 0.0)
    band = (ideal.freqs > 1000) & (ideal.freqs < 8000)
    assert np.max(np.abs(ideal.directivity.relative_db[2][band])) < 0.5  # omni: no beaming
    assert book.directivity.relative_db[2][band].mean() < -1.0  # beaming grows with frequency
    assert ideal.directivity.di_residual_db < book.directivity.di_residual_db + 1e-9


def test_repeatability_of_identical_setups_is_small():
    runs = [make_session("bookshelf", levels=(-20.0,), nearfield=False, seed=s) for s in (1, 2)]
    res = repeatability(runs)
    assert res.n_repeats == 2 and res.mean_std_db < 0.2
    with pytest.raises(ValueError):
        repeatability(runs[:1])


def test_loopback_floor_quantifies_the_method_floor():
    s = make_session("ideal", levels=(-10.0,), nearfield=False)
    floor = loopback_distortion_floor(s.recordings[0])
    assert floor.worst_db < -60.0
    s.recordings[0].loopback = None
    with pytest.raises(ValueError):
        loopback_distortion_floor(s.recordings[0])
