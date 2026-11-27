# AcoustiScore, David García (DavertBlaze), Medellín, Colombia, 2024
"""Capture layer: validation, session persistence and the hardware guard."""

import math
from dataclasses import replace

import numpy as np
import pytest

from acoustiscore.capture import SimulationBackend, run_session, validate_session, worst_status
from acoustiscore.capture.hardware import HardwareBackend
from acoustiscore.capture.validate import (
    ValidationLimits,
    check_clipping,
    estimate_snr_db,
    noise_levels,
)
from acoustiscore.datatypes import Recording
from acoustiscore.dsp import a_weighting_db
from acoustiscore.session import Session
from acoustiscore.simulation import get_profile
from helpers import FAST_SPEC, make_session


def test_clipping_is_detected():
    mic = np.zeros(FAST_SPEC.n_total)
    mic[1000:1010] = 1.0
    res = check_clipping(Recording(mic, FAST_SPEC.fs, FAST_SPEC), ValidationLimits())
    assert res.status == "fail" and res.value == 10.0


def test_noise_levels_and_a_weighting():
    rng = np.random.default_rng(0)
    x = rng.standard_normal(96_000) * 0.01
    nl = noise_levels(x, 48_000, 120.0)
    assert nl["dbfs"] == pytest.approx(-40.0, abs=0.2)
    assert nl["db_spl"] == pytest.approx(80.0, abs=0.2)
    assert nl["dbfs_a"] < nl["dbfs"]  # white noise loses level under A-weighting
    assert abs(float(a_weighting_db(np.array([1000.0]))[0])) < 0.1  # 0 dB at 1 kHz


def test_snr_estimate_is_sensible(ideal_session):
    rec = ideal_session.far_field()[-1]
    assert 40 < estimate_snr_db(rec, ideal_session.noise) < 80


def test_validate_session_flags_problems():
    s = make_session("ideal", levels=(-20.0,), nearfield=False, loopback=False)
    results = validate_session(s, spl_offset_db=122.0)
    assert any(r.name.startswith("loopback") and r.status == "warn" for r in results)
    assert worst_status(results) == "warn"
    hot = replace(s.recordings[0], mic=np.clip(s.recordings[0].mic * 1e4, -1, 1))
    assert worst_status(validate_session(replace(s, recordings=[hot]))) == "fail"


def test_session_roundtrip(tmp_path):
    s = make_session("ideal", levels=(-20.0,), angles=(0.0, 30.0), nearfield=True)
    s.save(tmp_path / "run")
    t = Session.load(tmp_path / "run")
    assert [(r.angle_deg, r.level_dbfs, r.nearfield) for r in t.recordings] == [
        (r.angle_deg, r.level_dbfs, r.nearfield) for r in s.recordings
    ]
    assert np.max(np.abs(t.recordings[0].mic - s.recordings[0].mic)) < 1e-7
    assert t.recordings[0].loopback is not None and t.mic_cal_text == s.mic_cal_text
    assert t.noise is not None and t.spec == s.spec and t.meta["mic_spl_offset_db"] == 122.0


def test_loading_a_non_session_fails(tmp_path):
    with pytest.raises(FileNotFoundError):
        Session.load(tmp_path)


def test_run_session_structure():
    s = run_session(SimulationBackend(get_profile("ideal"), 2), FAST_SPEC, (-30.0, -20.0), (0.0, 45.0),
                    noise_s=0.5, nearfield_level_dbfs=-30.0)
    assert len(s.recordings) == 2 * 2 + 1
    assert s.angles == [0.0, 45.0] and len(s.near_field()) == 1
    assert [r.level_dbfs for r in s.far_field(0.0)] == [-30.0, -20.0]


def test_hardware_backend_fails_clearly_without_portaudio():
    try:
        import sounddevice  # noqa: F401
    except (ImportError, OSError):
        with pytest.raises(RuntimeError, match="sounddevice"):
            HardwareBackend().play_record(FAST_SPEC)
    else:
        pytest.skip("PortAudio is available: the guard is not triggered")


def test_simulation_backend_name_and_idle_noise():
    b = SimulationBackend(get_profile("bookshelf"), 1)
    noise = b.record_idle(0.5, 48_000)
    rms_db = 20 * math.log10(float(np.sqrt(np.mean(noise**2))))
    assert b.name == "simulation:bookshelf" and -100 < rms_db < -70
