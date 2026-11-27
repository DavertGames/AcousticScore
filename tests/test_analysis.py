# AcoustiScore, David García (DavertBlaze), Medellín, Colombia, 2024
"""Algorithms must recover the response of a known simulated speaker."""

import numpy as np
import pytest
from scipy import signal as sps

from acoustiscore.analysis import analyze_session, parse_calibration
from acoustiscore.analysis.calibration import MicCalibration
from acoustiscore.analysis.impulse import deconvolve
from acoustiscore.analysis.phase import analyze_phase
from acoustiscore.analysis.spectrum import gated_response
from acoustiscore.analysis.windowing import GateConfig, make_gate
from acoustiscore.dsp import (
    biquad_sos,
    fractional_octave_smooth,
    group_delay_samples,
    log_grid,
    minimum_phase_spectrum,
    smooth_db,
    sos_response,
)
from acoustiscore.simulation import get_profile
from helpers import make_session

FS_SIM = 48_000 * 4


def _truth_db(profile, freqs):
    gain = 10 ** ((profile.speaker.sensitivity_db - profile.mic.spl_offset_db) / 20)
    return profile.speaker.linear_response(freqs, FS_SIM) * gain


def test_frequency_response_recovered_in_anechoic_conditions(ideal_session, ideal_analysis):
    p = get_profile("ideal")
    ir = deconvolve(ideal_session.far_field()[1])
    fr = gated_response(ir, ideal_analysis.gate, parse_calibration(ideal_session.mic_cal_text))
    grid = log_grid(60, 15_000, 24)
    err = smooth_db(fr.freqs, fr.h, 6, grid) - smooth_db(fr.freqs, _truth_db(p, fr.freqs), 6, grid)
    # Accuracy degrades towards f_min (here 40 Hz) because the gate truncates the IR;
    # these are starting targets, see docs/validation.md.
    assert np.max(np.abs(err[grid >= 100])) < 0.15
    assert np.max(np.abs(err)) < 0.5


def test_gating_removes_room_reflections(bookshelf_session):
    a = analyze_session(bookshelf_session)
    p = get_profile("bookshelf")
    grid = log_grid(a.gate.f_min_hz * 1.2, 15_000, 24)
    ir = deconvolve(bookshelf_session.far_field()[1])
    fr = gated_response(ir, a.gate, parse_calibration(bookshelf_session.mic_cal_text))
    err = smooth_db(fr.freqs, fr.h, 6, grid) - smooth_db(fr.freqs, _truth_db(p, fr.freqs), 6, grid)
    assert np.sqrt(np.mean(err**2)) < 0.5 and np.max(np.abs(err)) < 1.5


def test_first_reflection_and_fmin(bookshelf_session):
    a = analyze_session(bookshelf_session)
    assert abs(a.gate.reflection_s - 3.6e-3) < 4e-4  # floor bounce at 3.6 ms
    assert abs(a.gate.f_min_hz - 1.0 / a.gate.t_gate_s) < 1e-9
    assert 250 < a.gate.f_min_hz < 330


def test_no_reflection_uses_max_gate(ideal_analysis):
    assert ideal_analysis.gate.reflection_s is None
    assert ideal_analysis.gate.f_min_hz == pytest.approx(40.0)


def test_fixed_gate_mode(ideal_session):
    ir = deconvolve(ideal_session.far_field()[1])
    g = make_gate(ir, GateConfig(mode="fixed", fixed_ms=8.0))
    assert g.t_gate_s == pytest.approx(0.008) and g.f_min_hz == pytest.approx(125.0)


def test_distance_from_loopback(ideal_analysis):
    assert abs(ideal_analysis.quality.distance_m - 1.0) < 0.06


def test_calibration_parsing_and_correction():
    text = '"Sens Factor =-1.378dB, AGain =18dB, SERIAL: 7001234"\n20 -1.0\n1000 0.0\n20000 3.0\n'
    cal = parse_calibration(text)
    assert cal.sens_factor_db == -1.378 and cal.serial == "7001234"
    corr = cal.correction(np.array([20.0, 1000.0, 20000.0, 30000.0]))
    assert np.allclose(20 * np.log10(np.abs(corr)), [1.0, 0.0, -3.0, -3.0], atol=1e-9)


def test_calibration_with_phase_and_errors():
    cal = parse_calibration("100\t0\t10\n1000\t1\t20\n")
    assert cal.phase_deg is not None and len(cal.freqs) == 2
    with pytest.raises(ValueError):
        parse_calibration("1000 0\n")  # needs two rows
    with pytest.raises(ValueError):
        parse_calibration("100 0\n100 1\n")  # not increasing


def test_calibration_applied_then_removed_recovers_original():
    p = get_profile("bookshelf")
    cal = parse_calibration(p.mic.calibration_text())
    f = np.geomspace(30, 18_000, 50)
    mic_db = np.interp(np.log10(f), np.log10(cal.freqs), cal.db)
    measured = np.ones(len(f), dtype=complex) * 10 ** (mic_db / 20)
    assert np.allclose(np.abs(measured * cal.correction(f)), 1.0, atol=1e-9)


def test_smoothing_properties():
    f = np.linspace(1, 24_000, 48_000)
    out = log_grid(100, 10_000, 12)
    assert np.allclose(fractional_octave_smooth(f, np.full(len(f), 2.0), 6, out), 2.0)
    spike = np.ones(len(f))
    spike[np.argmin(abs(f - 1000))] = 1e6
    smoothed = fractional_octave_smooth(f, spike, 3, np.array([1000.0]))
    assert smoothed[0] < 1e6 / 100  # a one-bin spike is spread over 1/3 octave


def test_group_delay_pure_delay():
    h = np.zeros(512)
    h[100] = 1.0
    gd = group_delay_samples(h, 4096)
    assert np.allclose(gd, 100.0, atol=1e-6)


def test_group_delay_matches_analytic_highpass():
    sos = biquad_sos("highpass", 100.0, 0.7071, 0.0, 48_000)
    imp = np.zeros(16384)
    imp[0] = 1.0
    h = sps.sosfilt(sos, imp)
    gd = group_delay_samples(h, 1 << 15) / 48_000
    f = np.fft.rfftfreq(1 << 15, 1 / 48_000)
    phase = np.unwrap(np.angle(sos_response(sos, f[1:], 48_000)))
    analytic = -np.gradient(phase, 2 * np.pi * f[1:])
    for fc in (120, 200, 500):
        i = int(np.argmin(abs(f[1:] - fc)))
        assert abs(gd[1:][i] - analytic[i]) < 0.03 * abs(analytic[i]) + 1e-5


def test_minimum_phase_reconstruction_of_minimum_phase_system():
    sos = biquad_sos("peak", 1000.0, 2.0, 6.0, 48_000)
    f = np.fft.rfftfreq(1 << 15, 1 / 48_000)
    h = sos_response(sos, f, 48_000)
    h_min = minimum_phase_spectrum(np.abs(h))
    sel = (f > 200) & (f < 5000)
    assert np.max(np.abs(np.angle(h[sel] * np.conj(h_min[sel])))) < 0.05


def test_excess_group_delay_detects_allpass_and_ignores_pure_delay():
    fs, nfft = 48_000, 1 << 16
    sos = biquad_sos("allpass", 2000.0, 2.0, 0.0, fs)
    imp = np.zeros(2048)
    imp[0] = 1.0
    h = sps.sosfilt(sos, imp)
    seg = np.zeros(2048 + 100)
    seg[100:] = h  # extra 100-sample (2.08 ms) pure delay
    n_pre = 100
    res = analyze_phase(seg, fs, n_pre, log_grid(200, 10_000, 24), (200, 10_000), nfft=nfft)
    f = res.freqs
    peak = np.max(res.excess_gd_s[(f > 1500) & (f < 2600)])
    analytic = 4 * 2.0 / (2 * np.pi * 2000.0)  # 4Q/w0 at the all-pass centre
    assert abs(peak - analytic) < 0.35 * analytic
    assert abs(res.linear_delay_s) < 3e-3  # pure delay is removed, not scored
    far = res.excess_gd_s[(f > 6000) & (f < 9000)]
    assert np.max(np.abs(far)) < 0.25 * analytic


def test_session_uses_calibration_and_flags_it(bookshelf_session):
    a = analyze_session(bookshelf_session)
    assert a.quality.cal_applied and a.quality.loopback_used and a.quality.nearfield_used
    bookshelf_session_no_cal = make_session("ideal", levels=(-20.0,), nearfield=False)
    bookshelf_session_no_cal.mic_cal_text = None
    b = analyze_session(bookshelf_session_no_cal)
    assert not b.quality.cal_applied
    assert any("calibration" in n.lower() for n in b.notes)


def test_microphone_object_roundtrip():
    cal = MicCalibration(np.array([100.0, 1000.0]), np.array([0.0, 2.0]))
    assert abs(abs(cal.correction(np.array([1000.0]))[0]) - 10 ** (-2 / 20)) < 1e-12


def test_near_field_splice_recovers_bass(bookshelf_session):
    a = analyze_session(bookshelf_session)
    p = get_profile("bookshelf")
    f = a.freqs
    sel = (f >= 25) & (f <= 200)
    gain = 10 ** ((p.speaker.sensitivity_db - p.mic.spl_offset_db) / 20)
    truth = (20 * np.log10(np.abs(p.speaker.linear_response(f, FS_SIM))) + a.level_offset_db
             + 20 * np.log10(gain))
    err = a.splice6.level_db - truth
    assert np.max(np.abs(err[sel])) < 1.5
