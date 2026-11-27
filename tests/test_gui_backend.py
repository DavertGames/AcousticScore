# AcoustiScore, David García (DavertBlaze), Medellín, Colombia, 2026
"""Desktop interface engine: analyzer maths, inputs, local server and measurement job."""

import http.client
import json
import math
import re
import shutil
import signal
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import numpy as np
import pytest

from acoustiscore.gui import CREDIT
from acoustiscore.gui.analyzer import (
    FFT_SIZES,
    MODES,
    Settings,
    SpectrumAnalyzer,
    band_centers,
    c_weighting_db,
    weighting_curve,
)
from acoustiscore.gui.inputs import RingBuffer, SimulatedInput, list_devices, open_input
from acoustiscore.gui.measure_job import validate_params

FS = 48_000
STATIC = Path(__file__).resolve().parents[1] / "src" / "acoustiscore" / "gui" / "static"


def tone(freq, amp, n=32_768):
    return amp * np.sin(2 * np.pi * freq * np.arange(n) / FS)


# ------------------------------------------------------------------ analyzer
@pytest.mark.parametrize("mode", ["1/3", "1/12"])
def test_band_modes_read_a_resolved_tone_exactly(mode):
    a = SpectrumAnalyzer(FS, Settings(mode=mode, fft_size=16384))
    for freq, amp in [(1000.0, 1.0), (997.3, 0.5), (4000.0, 0.1)]:
        a.reset_average()
        levels = np.array(a.process(tone(freq, amp), 0.03)["bands"])
        assert levels.max() == pytest.approx(20 * math.log10(amp), abs=0.2)
        assert abs(math.log2(a.centres[int(np.argmax(levels))] / freq)) < 1.0 / MODES[mode]


def test_fine_mode_reads_a_tone_within_scalloping_loss():
    a = SpectrumAnalyzer(FS, Settings(mode="fine", fft_size=16384))
    for freq in (1000.0, 1234.5, 5000.0):
        a.reset_average()
        level = max(a.process(tone(freq, 0.5), 0.03)["bands"])
        assert -6.02 - 1.6 < level <= -6.02 + 0.1  # Hann scalloping is at most 1.42 dB


def test_noise_power_is_conserved_across_bands():
    rng = np.random.default_rng(0)
    a = SpectrumAnalyzer(FS, Settings(mode="1/3", averaging="inf", fft_size=16384))
    for _ in range(40):
        frame = a.process(rng.standard_normal(16384) * 0.1, 0.03)
    total = 10 * math.log10(sum(10 ** ((b - 3.0103) / 10) for b in frame["bands"]))
    assert total == pytest.approx(-20.0, abs=0.6)  # 0.1 rms = -20 dB; bands cover 18-22 kHz of 24 kHz
    slope = np.polyfit(np.log2(a.centres[5:]), frame["bands"][5:], 1)[0]
    assert slope == pytest.approx(3.0, abs=0.3)  # white noise rises 3 dB/octave in octave bands


def test_resolution_warning_matches_band_width():
    small = SpectrumAnalyzer(FS, Settings(mode="1/3", fft_size=4096))
    large = SpectrumAnalyzer(FS, Settings(mode="1/3", fft_size=32768))
    assert small.resolved_from_hz > 4 * large.resolved_from_hz * 0.99
    finer = SpectrumAnalyzer(FS, Settings(mode="1/12", fft_size=8192))
    assert finer.resolved_from_hz > small.resolved_from_hz / 2


def test_band_centres_cover_the_audio_range():
    for mode in MODES:
        c = band_centers(mode)
        assert c[0] < 21 and c[-1] > 19_000 and np.all(np.diff(c) > 0)
    assert len(band_centers("1/3")) == 31


def test_weighting_curves():
    f = np.array([100.0, 1000.0, 10_000.0])
    a, c = weighting_curve("A", f), weighting_curve("C", f)
    assert a[1] == pytest.approx(0.0, abs=0.1) and c[1] == pytest.approx(0.0, abs=0.1)
    assert a[0] == pytest.approx(-19.1, abs=0.2) and c[0] == pytest.approx(-0.3, abs=0.1)
    assert a[2] == pytest.approx(-2.5, abs=0.3)
    assert np.all(weighting_curve("Z", f) == 0.0)
    assert c_weighting_db(np.array([1000.0]))[0] == pytest.approx(0.0, abs=0.1)
    a_an = SpectrumAnalyzer(FS, Settings(mode="1/3", weighting="A", fft_size=16384))
    z_an = SpectrumAnalyzer(FS, Settings(mode="1/3", weighting="Z", fft_size=16384))
    x = tone(100.0, 0.5)
    difference = max(a_an.process(x, 0.03)["bands"]) - max(z_an.process(x, 0.03)["bands"])
    assert difference == pytest.approx(-19.1, abs=0.3)


def test_averaging_and_peak_hold_ballistics():
    settings = Settings(mode="1/3", averaging="slow", fft_size=8192, peak_hold_s=1.0, peak_decay_db_s=10.0)
    a = SpectrumAnalyzer(FS, settings)
    loud, quiet = tone(1000.0, 0.5, 8192), np.zeros(8192)
    for _ in range(40):
        a.process(loud, 0.05)
    first = a.process(quiet, 0.05)
    i = int(np.argmin(np.abs(a.centres - 1000.0)))
    assert first["bands"][i] > -20 and first["peaks"][i] == pytest.approx(-6.0, abs=0.3)  # slow average lags
    for _ in range(60):  # 3 s of silence: hold (1 s) then decay at 10 dB/s
        last = a.process(quiet, 0.05)
    # slow averaging (tau = 1 s) decays the power by exp(-3) = -13 dB after 3 s of silence
    assert first["bands"][i] - 15 < last["bands"][i] < first["bands"][i] - 10
    assert last["peaks"][i] >= last["bands"][i] - 1e-6  # a peak marker never sits below the level
    assert -6.0 - 20 < last["peaks"][i] < -6.0 - 8  # held ~1 s, then decaying at 10 dB/s
    a.reset_peaks()
    after = a.process(quiet, 0.05)  # after a reset the marker restarts from the current level
    assert after["peaks"][i] == pytest.approx(after["bands"][i], abs=1e-6)


def test_meters_clip_and_spl():
    a = SpectrumAnalyzer(FS, Settings(fft_size=8192, spl_offset_db=120.0))
    x = tone(1000.0, 0.5, 8192)
    frame = a.process(x, 0.03)
    assert frame["peak_dbfs"] == pytest.approx(-6.0, abs=0.1)
    assert frame["rms_dbfs"] == pytest.approx(-9.0, abs=0.1)
    assert frame["spl_a"] == pytest.approx(-9.0 + 120.0, abs=0.3) and not frame["clip"]
    assert a.process(np.clip(x * 4, -1, 1), 0.03)["clip"] is True
    assert SpectrumAnalyzer(FS).process(x, 0.03)["spl_a"] is None


def test_settings_validation_and_axis_change_flag():
    a = SpectrumAnalyzer(FS)
    assert a.configure(mode="1/6") is True and a.configure(weighting="A") is False
    assert a.configure(fft_size=4096) is False and a.window.shape == (4096,)
    bad_settings = ({"mode": "x"}, {"fft_size": 1000}, {"averaging": "x"}, {"weighting": "Q"},
                    {"tilt_db_per_oct": 50})
    for bad in bad_settings:
        with pytest.raises(ValueError):
            a.configure(**bad)
    assert 8192 in FFT_SIZES


def test_tilt_adds_a_constant_slope_per_octave():
    # In 1/3-octave bands pink noise is already flat, so +3 dB/oct shows up as a +3 dB/oct slope.
    # (The tilt is meant for the Fine/FFT view, where pink noise falls 3 dB/oct.)
    inp = SimulatedInput("ideal")
    inp.fill(FS)
    a = SpectrumAnalyzer(FS, Settings(mode="1/3", averaging="inf", fft_size=16384, tilt_db_per_oct=3.0))
    for _ in range(40):
        inp.fill(1024)
        frame = a.process(inp.latest(16384), 0.03)
    sel = (a.centres > 200) & (a.centres < 10_000)
    slope = np.polyfit(np.log2(a.centres[sel]), np.array(frame["bands"])[sel], 1)[0]
    assert slope == pytest.approx(3.0, abs=0.5)


# -------------------------------------------------------------------- inputs
def test_device_listing_always_offers_simulated_microphones():
    inputs, outputs, error = list_devices()
    ids = [d.id for d in inputs]
    assert {"sim:ideal", "sim:bookshelf", "sim:fullrange", "sim:budget"} <= set(ids)
    assert all(d.kind == "simulated" for d in inputs if d.id.startswith("sim:"))
    assert error is None or "unavailable" in error  # no PortAudio in CI: reported, not raised
    assert isinstance(outputs, list)


def test_ring_buffer_returns_latest_samples_in_order():
    rb = RingBuffer(8)
    rb.write(np.arange(5.0))
    assert np.array_equal(rb.latest(8), [0, 0, 0, 0, 1, 2, 3, 4])  # short history is zero padded
    assert np.array_equal(rb.latest(3), [2, 3, 4])
    rb.write(np.arange(5.0, 12.0))
    assert np.array_equal(rb.latest(8), np.arange(4.0, 12.0))
    rb.write(np.arange(100.0, 120.0))  # larger than the buffer: keeps the newest
    assert np.array_equal(rb.latest(4), [116, 117, 118, 119])


def test_simulated_input_shows_the_speaker_response_against_pink():
    def levels(name):
        src = SimulatedInput(name)
        src.fill(FS)
        a = SpectrumAnalyzer(FS, Settings(mode="1/3", averaging="inf", fft_size=16384))
        for _ in range(40):
            src.fill(1024)
            frame = a.process(src.latest(16384), 0.03)
        return a, np.array(frame["bands"])

    a, ideal = levels("ideal")
    _, budget = levels("budget")
    sel = (a.centres > 100) & (a.centres < 10_000)
    slope = np.polyfit(np.log2(a.centres[sel]), ideal[sel], 1)[0]
    assert slope == pytest.approx(0.0, abs=0.4)  # flat against the pink reference
    diff = budget - ideal
    at = lambda f: float(np.interp(f, a.centres, diff))  # noqa: E731
    assert at(380) > 3.5 and at(3200) < -4.0 and at(100) < 0.5  # the budget profile's known defects


def test_simulated_input_streams_in_real_time():
    src = SimulatedInput("bookshelf")
    src.start()
    try:
        time.sleep(0.4)
        assert float(np.std(src.latest(2048))) > 1e-3
    finally:
        src.stop()


def test_open_input_validates_ids():
    assert open_input("sim:ideal", 1, 44_100).fs == 44_100
    for bad in ("bogus", "hw:abc", "sim:"):
        with pytest.raises((ValueError, KeyError)):
            open_input(bad)


# ---------------------------------------------------------------- parameters
def test_measure_params_are_validated():
    raw = {"source": "simulation", "profile": "budget", "levels": [-30, -10], "angles": [0, 30]}
    ok = validate_params(raw)
    assert ok["levels"] == [-30.0, -10.0] and ok["profile"] == "budget" and ok["nearfield"] is True
    for bad in (
        {"source": "x"}, {"levels": []}, {"levels": [-30, 3]}, {"levels": [-80]}, {"angles": [30]},
        {"angles": [0] * 12}, {"duration": 1}, {"duration": 99}, {"profile": "nope"}, {"fs": 12345},
        {"mic_cal_text": "garbage"},
    ):
        with pytest.raises(ValueError):
            validate_params({"source": "simulation", **bad})


def test_hardware_measurement_requires_safety_ack_and_caps_the_level():
    base = {"source": "hardware", "input_device": "hw:1", "output_device": "hw:2", "levels": [-20]}
    with pytest.raises(ValueError, match="safety"):
        validate_params(base)
    with pytest.raises(ValueError, match="levels"):
        validate_params({**base, "ack_safety": True, "levels": [-3]})  # hot signal refused
    with pytest.raises(ValueError):
        validate_params({**base, "ack_safety": True, "input_device": "sim:ideal"})
    p = validate_params({**base, "ack_safety": True, "loopback_channel": 2})
    assert (p["input_device"], p["output_device"], p["loopback_channel"]) == (1, 2, 2)


# -------------------------------------------------------------------- server
def test_index_is_served_with_token_and_credit(gui_server):
    status, body = gui_server.request("GET", "/")
    html = body.decode("utf-8")
    assert status == 200 and gui_server.token in html and "__TOKEN__" not in html
    assert CREDIT in html and "Made by David García (DavertBlaze)" in html and "2026" in html
    for name in ("app.js", "viz.js", "app.css", "favicon.svg"):
        assert gui_server.request("GET", f"/{name}")[0] == 200
    assert gui_server.request("GET", "/../pyproject.toml")[0] == 404
    assert gui_server.request("GET", "/secret.txt")[0] == 404


def test_requests_are_protected_against_other_sites(gui_server):
    assert gui_server.request("GET", "/api/state", host="evil.example.com")[0] == 403  # DNS rebinding
    assert gui_server.request("POST", "/api/input/stop", {}, token=False)[0] == 403
    assert gui_server.request("POST", "/api/measure/start", {"source": "simulation"}, token=False)[0] == 403
    conn = http.client.HTTPConnection("127.0.0.1", gui_server.port, timeout=5)
    conn.request("GET", "/api/stream?token=wrong", headers={"Host": f"127.0.0.1:{gui_server.port}"})
    assert conn.getresponse().status == 403
    with pytest.raises(ValueError):
        from acoustiscore.gui.server import create_server

        create_server(host="0.0.0.0")  # noqa: S104  (must refuse to listen on all interfaces)


def test_state_lists_devices_and_settings(gui_server):
    status, st = gui_server.request("GET", "/api/state")
    assert status == 200 and st["credit"] == CREDIT and st["running"] is False
    assert any(d["id"] == "sim:bookshelf" for d in st["inputs"])
    assert st["settings"]["mode"] == "1/3" and len(st["axis"]["centres"]) == 31


def test_live_analyzer_streams_frames_and_applies_settings(gui_server):
    body = {"device": "sim:fullrange", "channel": 1, "fs": 48000}
    status, st = gui_server.request("POST", "/api/input", body)
    assert status == 200 and st["running"] is True and st["input"]["device"] == "sim:fullrange"
    conn = http.client.HTTPConnection("127.0.0.1", gui_server.port, timeout=8)
    host = {"Host": f"127.0.0.1:{gui_server.port}"}
    conn.request("GET", f"/api/stream?token={gui_server.token}", headers=host)
    resp = conn.getresponse()
    assert resp.status == 200 and resp.getheader("Content-Type") == "text/event-stream"
    axis_seen, frames = None, []
    event = ""
    while len(frames) < 4:
        line = resp.readline().decode().strip()
        if line.startswith("event:"):
            event = line[6:].strip()
        elif line.startswith("data:"):
            payload = json.loads(line[5:])
            if event == "axis":
                axis_seen = payload
            else:
                frames.append(payload)
            event = ""
    conn.close()
    assert axis_seen and len(axis_seen["centres"]) == len(frames[0]["bands"]) == 31
    assert {"bands", "peaks", "peak_dbfs", "rms_dbfs", "clip", "spl_a", "t"} <= set(frames[0])
    assert -140 <= max(frames[-1]["bands"]) < 0
    changes = {"mode": "1/6", "weighting": "A", "fft_size": 16384, "spl_offset_db": 120}
    status, st = gui_server.request("POST", "/api/settings", changes)
    assert status == 200 and len(st["axis"]["centres"]) == 61 and st["settings"]["fft_size"] == 16384
    assert gui_server.request("POST", "/api/settings", {"mode": "nonsense"})[0] == 400
    assert gui_server.request("POST", "/api/settings", {"mode": "1/3", "weighting": "Z", "fft_size": 8192,
                                                        "spl_offset_db": None, "reset_peaks": True})[0] == 200
    status, _ = gui_server.request("POST", "/api/input", {"device": "hw:999999"})
    assert status in (400, 500)  # reported as an error, the server keeps running
    assert gui_server.request("POST", "/api/input/stop", {})[1]["running"] is False


def test_full_measurement_through_the_interface(gui_server):
    params = {"source": "simulation", "profile": "bookshelf", "levels": [-30, -20, -10], "angles": [0],
              "duration": 2, "nearfield": True}
    assert gui_server.request("POST", "/api/measure/start", {**params, "levels": [5]})[0] == 400
    assert gui_server.request("POST", "/api/measure/start", params)[0] == 200
    assert gui_server.request("POST", "/api/measure/start", params)[0] == 400  # already running
    snap = {}
    for _ in range(240):
        snap = gui_server.request("GET", "/api/measure/status")[1]
        if snap["state"] in ("done", "error"):
            break
        time.sleep(0.5)
    assert snap["state"] == "done", snap
    r = snap["result"]
    assert 70 < r["total"] <= 100 and r["grade"] and len(r["categories"]) == 6
    assert any(c["name"] == "directivity" and not c["available"] for c in r["categories"])
    assert r["quality"]["nearfield_used"] is True and r["olive"].startswith("Preference estimate: N/A")
    assert any("Sweep" in line for line in snap["log"])
    status, html = gui_server.request("GET", r["report_url"])
    assert status == 200 and b"Why this score?" in html
    assert Path(r["folder"], "meta.json").is_file()
    assert gui_server.request("GET", "/runs/run_20200101_000000/report.html")[0] == 404
    assert gui_server.request("GET", "/runs/../../etc/passwd")[0] == 404
    assert gui_server.request("POST", "/api/open", {"url": "/etc/passwd"})[0] == 400


def test_measurement_can_be_cancelled(gui_server):
    params = {"source": "simulation", "profile": "ideal", "levels": [-30], "angles": [0, 30, 60],
              "duration": 2, "nearfield": False}
    assert gui_server.request("POST", "/api/measure/start", params)[0] == 200
    assert gui_server.request("POST", "/api/measure/cancel", {})[0] == 200
    for _ in range(120):
        snap = gui_server.request("GET", "/api/measure/status")[1]
        if snap["state"] in ("done", "error"):
            break
        time.sleep(0.25)
    assert snap["state"] == "error" and "Cancelled" in snap["error"]


# ------------------------------------------------------------------ frontend
def test_every_element_id_used_by_the_script_exists_in_the_page():
    html = (STATIC / "index.html").read_text(encoding="utf-8")
    used = set(re.findall(r"\$\('([A-Za-z0-9_]+)'\)", (STATIC / "app.js").read_text(encoding="utf-8")))
    missing = [i for i in sorted(used) if f'id="{i}"' not in html]
    assert not missing, f"ids used in app.js but absent from index.html: {missing}"
    assert len(re.findall(r'id="([^"]+)"', html)) == len(set(re.findall(r'id="([^"]+)"', html)))  # unique


def test_page_is_self_contained_offline():
    for name in ("index.html", "app.css", "app.js", "viz.js"):
        text = (STATIC / name).read_text(encoding="utf-8")
        assert not re.search(r"""(src|href)=["']https?://""", text), f"{name} loads a remote resource"
        assert "cdn." not in text and "googleapis" not in text


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
@pytest.mark.parametrize("script", ["test_viz.js", "test_app_smoke.js"])
def test_javascript_tests(script):
    root = Path(__file__).resolve().parent / "js"
    result = subprocess.run(["node", str(root / script)], capture_output=True, text=True, check=False)
    assert result.returncode == 0, (result.stdout + result.stderr)[-1500:]


@pytest.mark.skipif(sys.platform == "win32", reason="uses POSIX signals")
def test_launcher_serves_the_page_and_exits_cleanly(tmp_path):
    proc = subprocess.Popen(
        [sys.executable, "-m", "acoustiscore", "gui", "--no-window", "--data-dir", str(tmp_path)],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
    )
    try:
        url = None
        for _ in range(60):
            line = proc.stdout.readline()
            match = re.search(r"Interface: (http://\S+)", line)
            if match:
                url = match.group(1)
                break
        assert url, "the launcher did not print its address"
        with urllib.request.urlopen(url, timeout=10) as resp:
            page = resp.read().decode("utf-8")
        assert "AcoustiScore" in page and "Made by David García (DavertBlaze)" in page
        with urllib.request.urlopen(url + "api/state", timeout=10) as resp:
            assert json.loads(resp.read())["credit"] == CREDIT
    finally:
        proc.send_signal(signal.SIGINT)
        try:
            code = proc.wait(timeout=15)
        except subprocess.TimeoutExpired:
            proc.kill()
            code = -1
    assert code == 0
